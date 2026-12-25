"""In a public repo, a hole reaches its owner and nobody else."""

import base64
import gzip
import json
from pathlib import Path
from typing import Any

import pytest
import scan_intake
from goblin.github.client import Client
from goblin.scans import private
from goblin.scans.filing import Run, draft_findings
from goblin.scans.finding import read_answer

from tests.github.fake import Answer, FakeGitHub, set_pages
from tests.scans.conftest import COMMIT, FLAW, Scan, filed, set_privacy

ALERTS = "/repos/o/r/code-scanning/alerts"
REPORTS = "/repos/o/r/code-scanning/sarifs"
HOLE = FLAW | {"hole": True, "title": "Anyone can open any cart"}

pytestmark = pytest.mark.usefixtures("app")


@pytest.fixture(name="_public", autouse=True)
def public_repo(fake: FakeGitHub) -> None:
    """Open the repo to everyone, with code scanning ready and no alert yet."""
    set_privacy(fake, private=False)
    set_alerts(fake, [])
    fake.on("POST", REPORTS, Answer(202, {"id": "r1"}))
    fake.on("GET", f"{REPORTS}/r1", Answer(body={"processing_status": "complete"}))


def set_alerts(fake: FakeGitHub, alerts: list[dict[str, Any]]) -> None:
    """Answer with every alert from the scans."""
    set_pages(fake, ALERTS, alerts, query="tool_name=App+Goblin&")


def reports(fake: FakeGitHub) -> list[dict[str, Any]]:
    """Unpack what was sent to code scanning."""
    sent = [body for _, path, body in fake.changes() if path == REPORTS]
    found = [json.loads(gzip.decompress(base64.b64decode(b["sarif"]))) for b in sent]
    for report in found:
        # The first part is always there and never has anything in it.
        assert report["runs"].pop(0)["results"] == []
    return found


def alert(run: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Make up the alert that GitHub shows for one part of a report."""
    (result,) = run["results"]
    path = result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    return {
        "number": 1,
        "state": "open",
        "rule": {"description": result["message"]["text"]},
        "most_recent_instance": {
            "category": run["automationDetails"]["id"].rstrip("/"),
            "location": {"path": path},
        },
    } | changes


def file(scan: str, path: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """File what a scan found, and return what the public log says."""
    assert scan_intake.main(["file", "--scan", scan, str(path)]) == 0
    said = capsys.readouterr()
    assert not said.err
    return said.out


@pytest.mark.parametrize(
    "name, finding",
    [
        ("bugs", HOLE),
        ("bugs", FLAW | {"hole": None}),
        ("security", FLAW),
        ("security", HOLE),
    ],
)
def test_nothing_public_gives_a_hole_away(
    fake: FakeGitHub,
    scan: Scan,
    capsys: pytest.CaptureFixture[str],
    name: str,
    finding: dict[str, Any],
) -> None:
    """There's no issue, title or label, and the log reads like a quiet week's."""
    quiet = file(name, scan(), capsys)
    made_up = str(FLAW["code"]).replace("sum", "max")
    assert file(name, scan(finding | {"code": made_up}), capsys) == quiet
    assert file(name, scan(finding), capsys) == quiet

    assert [path for _, path, _ in fake.changes()] == [REPORTS] * 3
    assert [len(report["runs"]) for report in reports(fake)] == [0, 0, 1]


def test_the_owner_gets_the_whole_story(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """The alert has the place, the words and how bad it is, on the main branch."""
    file("security", scan(HOLE), capsys)

    ((_, _, sent),) = fake.changes()
    assert (sent["commit_sha"], sent["ref"]) == (COMMIT, "refs/heads/main")
    ((run,),) = (report["runs"] for report in reports(fake))
    (rule,) = run["tool"]["driver"]["rules"]
    (result,) = run["results"]
    assert result["message"]["text"] == HOLE["title"]
    assert result["ruleId"] == rule["id"]
    assert result["locations"][0]["physicalLocation"] == {
        "artifactLocation": {"uri": "src/cart.py"},
        "region": {"startLine": 3},
    }
    assert "> Open an empty cart. The page crashes." in rule["help"]["markdown"]
    assert "until you say yes" in rule["help"]["text"]
    assert rule["properties"]["security-severity"] == "8.0"


def test_a_plain_bug_still_becomes_an_issue(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """The log counts only what's public."""
    plain = FLAW | {"code": "def average(prices):", "title": "Wrong total"}

    said = file("bugs", scan(HOLE, plain), capsys)

    assert said.startswith("Filed #12. This repo is public.")
    assert [each["title"] for each in filed(fake)] == ["Wrong total"]
    assert len(reports(fake)) == 1


def test_a_private_repo_keeps_everything_in_issues(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only people with access can read those anyway."""
    set_privacy(fake, private=True)

    assert file("security", scan(HOLE), capsys) == "Filed #12.\n"
    assert not reports(fake)


@pytest.mark.parametrize("state", ["open", "dismissed", "fixed"])
def test_the_owner_is_told_once(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str], state: str
) -> None:
    """An alert that was closed doesn't come back."""
    file("security", scan(HOLE), capsys)
    ((run,),) = (report["runs"] for report in reports(fake))
    other = alert(run, number=2)
    other["most_recent_instance"] = {"category": None, "location": {"path": "x"}}
    set_alerts(fake, [other, alert(run, state=state)])

    file("security", scan(HOLE), capsys)

    assert [len(report["runs"]) for report in reports(fake)] == [1, 0]


def test_only_the_three_worst_are_told(
    tmp_path: Path, fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each has a category of its own, so one can't close another."""
    lines = [f"open_door({number})" for number in range(5)]
    (tmp_path / "app/src/cart.py").write_text("\n".join(lines), encoding="utf-8")
    levels = ["low", "medium", "critical", "low", "high"]
    found = [
        HOLE | {"code": code, "title": level, "severity": level}
        for code, level in zip(lines, levels, strict=True)
    ]

    file("security", scan(*found), capsys)

    (report,) = reports(fake)
    titles = [run["results"][0]["message"]["text"] for run in report["runs"]]
    assert titles == ["critical", "high", "medium"]
    assert len({run["automationDetails"]["id"] for run in report["runs"]}) == 3


def test_the_next_scan_hears_what_the_owner_was_told(
    tmp_path: Path, fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file stays on the machine, and the log counts only the issues."""
    file("security", scan(HOLE), capsys)
    ((run,),) = (report["runs"] for report in reports(fake))
    set_alerts(fake, [alert(run)])

    assert scan_intake.main(["known", "--scan", "security", "known.json"]) == 0

    assert capsys.readouterr().out == "Earlier scans filed 0.\n"
    saved = json.loads((tmp_path / "app/known.json").read_text(encoding="utf-8"))
    assert saved == [{"title": HOLE["title"], "state": "open", "body": "src/cart.py"}]


def test_a_repo_that_never_had_an_alert_is_fine(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub says "not found" there, and the first report changes that."""
    fake.on(
        "GET",
        f"{ALERTS}?tool_name=App+Goblin&per_page=100&page=1",
        Answer(404, {"message": "no analysis found"}),
    )

    file("security", scan(HOLE), capsys)

    assert len(reports(fake)) == 1


@pytest.mark.parametrize("findings", [[], [HOLE]])
def test_a_missing_private_place_shows_in_every_week(
    fake: FakeGitHub,
    scan: Scan,
    capsys: pytest.CaptureFixture[str],
    findings: list[dict[str, Any]],
) -> None:
    """If it only failed with a hole, a red run would give the hole away."""
    fake.on(
        "GET",
        f"{ALERTS}?tool_name=App+Goblin&per_page=100&page=1",
        Answer(403, {"message": "Code scanning is off"}),
    )

    path = str(scan(*findings))
    assert scan_intake.main(["file", "--scan", "security", path]) == 1

    assert capsys.readouterr().err == f"{private.UNAVAILABLE}\n"
    assert not filed(fake)


@pytest.mark.parametrize("method, path", [("POST", REPORTS), ("GET", f"{REPORTS}/r1")])
def test_a_failed_save_looks_the_same_with_and_without_a_hole(
    fake: FakeGitHub,
    scan: Scan,
    capsys: pytest.CaptureFixture[str],
    method: str,
    path: str,
) -> None:
    """GitHub's reason can quote the report, so that stays out too."""
    fake.on(method, path, Answer(400, {"message": "Bad: open any cart"}))
    weeks: list[list[dict[str, Any]]] = [[], [HOLE]]
    said = []

    for week in weeks:
        log = str(scan(*week))
        assert scan_intake.main(["file", "--scan", "security", log]) == 1
        said.append(capsys.readouterr())

    assert said[0] == said[1]
    assert said[0].err == f"{private.UNAVAILABLE}\n"


def test_a_plain_bug_is_filed_without_a_private_place(
    fake: FakeGitHub, scan: Scan, capsys: pytest.CaptureFixture[str]
) -> None:
    """The run still turns red, because a hole would have nowhere to go."""
    off = Answer(403, {"message": "Code scanning is off"})
    fake.on("GET", f"{ALERTS}?tool_name=App+Goblin&per_page=100&page=1", off)

    assert scan_intake.main(["known", "--scan", "bugs", "known.json"]) == 0
    assert scan_intake.main(["known", "--scan", "security", "known.json"]) == 1
    capsys.readouterr()
    plain = FLAW | {"code": "def average(prices):"}
    assert scan_intake.main(["file", "--scan", "bugs", str(scan(plain, HOLE))]) == 1

    said = capsys.readouterr()
    assert said.out.startswith("Filed #12.")
    assert said.err == f"{private.UNAVAILABLE}\n"


def test_nothing_is_told_from_another_branch(
    fake: FakeGitHub,
    scan: Scan,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pull request from that branch could show the alert to everyone."""
    monkeypatch.setenv("GITHUB_REF", "refs/heads/feature")

    assert scan_intake.main(["file", "--scan", "security", str(scan(HOLE))]) == 1

    assert capsys.readouterr().err == f"{private.UNAVAILABLE}\n"
    assert not reports(fake)


@pytest.mark.parametrize("status, waits", [("pending", 10), ("failed", 0)])
def test_a_report_that_was_not_read_is_no_success(
    fake: FakeGitHub, scan: Scan, tmp_path: Path, status: str, waits: int
) -> None:
    """GitHub takes a report first and reads it later."""
    fake.on("GET", f"{REPORTS}/r1", Answer(body={"processing_status": status}))
    run = Run("o/r", tmp_path / "app", COMMIT, "https://github.com", "77")
    drafts = draft_findings(run, read_answer(scan(HOLE)))
    waited: list[float] = []

    with pytest.raises(private.NoPrivatePlaceError):
        private.tell_owner(
            Client("not-a-real-key", fake.url),
            "o/r",
            (COMMIT, "refs/heads/main"),
            drafts,
            waited.append,
        )

    assert waited == [private.SECONDS] * waits
