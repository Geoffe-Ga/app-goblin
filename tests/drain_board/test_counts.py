"""The counting script, against a pretend GitHub."""

import json
import re
import subprocess
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from drain_board import counts
from drain_board.reports import read_report

NOW = datetime(2026, 1, 15, 20, 7, tzinfo=UTC)
START = "2026-01-15T10:00:00Z"
Issue = tuple[datetime, datetime | None]
# The script as it was at this version. When you change it, raise VERSION there and
# write down both again, or the hourly check's old copy goes unnoticed.
WRITTEN_AT = (
    2,
    "f19c0825018708f7830e8b712dc7ac57"  # pragma: allowlist secret
    "18a5a2f6a75b29fd34c77168e204188c",  # pragma: allowlist secret
)


class GitHub:
    """Answer searches over made-up issues, a page at a time."""

    def __init__(self, repos: dict[str, list[Issue]]) -> None:
        """Remember the issues, and every question."""
        self.repos = repos
        self.asked: list[str] = []

    def __call__(self, question: str, page: int) -> dict[str, Any]:
        """Search the way GitHub does."""
        self.asked.append(question)
        repo = re.findall(r"repo:(\S+)", question)[0]
        if repo not in self.repos:
            raise counts.SearchError(missing=True)
        issues = self.repos[repo]
        if "is:open" in question:
            return {"total_count": sum(c is None for _, c in issues), "items": []}
        field, first, last = re.findall(r"(created|closed):(\S+)\.\.(\S+)", question)[0]
        moments = [i[field == "closed"] for i in issues]
        low, high = counts.moment(first), counts.moment(last)
        hits = [m for m in moments if m and low <= m <= high]
        rows = hits[: counts.MOST][(page - 1) * 100 : page * 100]
        items = [{f"{field}_at": m.strftime(counts.STAMP)} for m in rows]
        return {"total_count": len(hits), "items": items}


def at(hour: float) -> datetime:
    """Name a moment by the hours since the start."""
    return counts.moment(START) + timedelta(hours=hour)


def test_it_counts_by_the_hour() -> None:
    issues: list[Issue] = [(at(-9), at(0.5)), (at(1), None), (at(1.9), at(3))]
    counted = counts.count_repo(GitHub({"you/a": issues}), "you/a", START, NOW)
    assert counted["open"] == 1
    assert counted["hours"] == [[0, 0, 1], [1, 2, 0], [3, 0, 1]]
    # The server takes exactly this.
    assert read_report([counted], int(NOW.timestamp()) // 3600)


def test_no_issue_is_lost_past_githubs_limit(
    capsys: pytest.CaptureFixture[str],
) -> None:
    issues: list[Issue] = [(at(i / 300), None) for i in range(2500)]
    counted = counts.count_repo(GitHub({"you/a": issues}), "you/a", START, NOW)
    assert sum(filed for _, filed, _ in counted["hours"]) == 2500
    assert capsys.readouterr().err == ""


def test_a_flood_in_one_second_ends_with_a_warning(
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = GitHub({"you/a": [(at(1), None)] * 1200})
    counted = counts.count_repo(github, "you/a", START, NOW)
    assert counted["hours"] == [[1, 1000, 0]]
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err == (
        "Warning: the count for you/a is too low. 1200 issues were created in the "
        "second from 2026-01-15T11:00:00Z, and GitHub returns 1000 at most.\n"
    )


def test_it_asks_only_about_listed_repos_and_leaves_epics_out() -> None:
    github = GitHub({"you/a": []})
    listed = [{"repo": "you/a", "from": START}, {"repo": "you/gone", "from": START}]
    counted = counts.count_all(github, listed, NOW)
    assert [r["repo"] for r in counted["report"]["repos"]] == ["you/a"]
    assert counted["unseen"] == ["you/gone"]
    assert all(re.match(r"repo:you/(a|gone) is:issue ", q) for q in github.asked)
    assert all("-label:epic" in q for q in github.asked)


def test_a_failed_search_sends_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def busy(_question: str, _page: int) -> dict[str, Any]:
        raise counts.SearchError(missing=False)

    file = tmp_path / "list.json"
    file.write_text(json.dumps({"repos": [{"repo": "you/a", "from": START}]}))
    monkeypatch.setattr(counts, "search_github", busy)
    assert counts.main([str(file)]) == 1
    assert capsys.readouterr().out == ""
    monkeypatch.setattr(counts, "search_github", GitHub({"you/a": []}))
    assert counts.main([str(file)]) == 0
    assert json.loads(capsys.readouterr().out)["report"]["repos"][0]["open"] == 0
    assert counts.main([]) == 2


def refusal(why: str) -> str:
    """Write a 422 the way GitHub's search does."""
    return json.dumps(
        {
            "message": "Validation Failed",
            "errors": [{"message": why, "resource": "Search", "field": "q"}],
            "status": "422",
        }
    )


UNSEEN = refusal(
    "The listed users and repositories cannot be searched either because the resources "
    "do not exist or you do not have permission to view them."
)
BAD_DATE = refusal('"2026-13-45" is not a recognized date/time format.')


@pytest.mark.parametrize(
    ("code", "out", "err", "missing"),
    [
        (1, UNSEEN, "gh: Validation Failed (HTTP 422)", True),
        (1, BAD_DATE, "gh: Validation Failed (HTTP 422)", False),
        (1, "", "gh: Validation Failed (HTTP 422)", False),
        (1, "", "gh: rate limit exceeded (HTTP 403)", False),
        (0, '{"total_count":1,"incomplete_results":true,"items":[]}', "", False),
    ],
)
def test_it_reads_githubs_refusals(
    monkeypatch: pytest.MonkeyPatch, code: int, out: str, err: str, missing: bool
) -> None:
    monkeypatch.setattr(counts, "PAUSE", 0)
    done = subprocess.CompletedProcess([], code, out, err)
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_more: done)
    with pytest.raises(counts.SearchError) as raised:
        counts.search_github("repo:you/a", 1)
    assert raised.value.missing is missing


def test_it_reads_githubs_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(counts, "PAUSE", 0)
    done = subprocess.CompletedProcess([], 0, '{"total_count":0,"items":[]}', "")
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_more: done)
    assert counts.search_github("repo:you/a", 1)["total_count"] == 0


def test_a_changed_script_has_a_new_version() -> None:
    held = sha256(Path(counts.__file__).read_bytes()).hexdigest()
    assert (counts.VERSION, held) == WRITTEN_AT


def test_the_report_names_the_version_that_made_it() -> None:
    counted = counts.count_all(GitHub({"you/a": []}), [], NOW)
    assert counted["report"]["script"] == counts.VERSION
