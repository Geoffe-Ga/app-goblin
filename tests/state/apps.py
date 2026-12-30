"""Made-up apps, in a folder or on the pretend GitHub, and a way to ask about them."""

import base64
import json
from pathlib import Path
from typing import Any

import pytest
import where_was_i

from tests.github.fake import Answer, FakeGitHub, set_pages

FOLDER = "/repos/o/r/contents/docs/goblin"
TOP = "/repos/o/r/git/trees/HEAD"
TREE = f"{TOP}?recursive=1"
PULLS = "/repos/o/r/pulls"
COMMIT = "ab" * 20
ISSUES = "/repos/o/r/issues"
OLDEST_FIRST = "state=all&sort=created&direction=asc&"
PAUSED = "state=open&labels=paused&"

IDEA = "# The idea\n\nA booking page for my salon.\n"
INTERVIEWED = IDEA + "\n## Interview answers\n\n- One location.\n"
DECIDED = {"IDEA.md": INTERVIEWED, "DECISIONS.md": "x"}
SCOPED = DECIDED | {"SPEC.md": "x", "SCOPE.md": "x"}


def fill(folder: Path, files: dict[str, str]) -> Path:
    """Write planning files into a folder."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


# How comments are asked for, and when the note on the main branch changed last.
NEWEST_FIRST = "sort=created&direction=desc&"
SINCE = "since=2026-12-20T00%3A00%3A00Z&"
NOTE_CHANGED = "/repos/o/r/commits?path=docs/goblin/HANDOFF.md&per_page=1"


def put_on_github(fake: FakeGitHub, files: dict[str, str]) -> None:
    """Pretend that a repo holds these planning files."""
    repo = {"full_name": "o/r", "default_branch": "main", "private": True}
    fake.on("GET", "/repos/o/r", Answer(body=repo))
    fake.on("GET", "/repos/o/r/commits?per_page=1", Answer(body=[{"sha": "ab"}]))
    listed = [
        {"name": name, "type": "file", "size": len(text)}
        for name, text in files.items()
    ]
    fake.on("GET", FOLDER, Answer(body=listed))
    put_checks_on_github(fake, "success")
    set_pages(fake, PULLS, [], query="state=open&")
    set_pages(fake, ISSUES, [], query=PAUSED)
    set_pages(fake, ISSUES, [], query=OLDEST_FIRST)
    for query in (NEWEST_FIRST, NEWEST_FIRST + SINCE):
        set_pages(fake, f"{ISSUES}/comments", [], query=query)
    dated = {"commit": {"committer": {"date": "2026-12-20T00:00:00Z"}}}
    fake.on("GET", NOTE_CHANGED, Answer(body=[dated]))
    tree = [
        {"path": f"docs/goblin/{name}", "type": "blob", "sha": "ab"} for name in files
    ]
    fake.on("GET", TREE, Answer(body={"tree": tree}))
    fake.on("GET", TOP, Answer(body={"tree": []}))
    for name in ("IDEA.md", "DECISIONS.md"):
        put_file_on_github(fake, name, files.get(name, ""))


def put_file_on_github(fake: FakeGitHub, name: str, text: str) -> None:
    """Pretend that docs/goblin holds a file with this text."""
    # GitHub breaks long text into lines, as this does.
    content = base64.encodebytes(text.encode()).decode()
    fake.on("GET", f"{FOLDER}/{name}", Answer(body={"content": content}))


def ask(
    capsys: pytest.CaptureFixture[str], *arguments: str, api: str = ""
) -> dict[str, Any]:
    """Run the script and return its answer."""
    assert where_was_i.main(list(arguments), api=api) == 0
    answer: dict[str, Any] = json.loads(capsys.readouterr().out)
    return answer


def refuse(capsys: pytest.CaptureFixture[str], fake: FakeGitHub) -> str:
    """Ask about a repo that can't be read, and return what the script says."""
    assert where_was_i.main(["--repo", "o/r"], api=fake.url) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    return captured.err


def put_checks_on_github(fake: FakeGitHub, *results: str) -> None:
    """Pretend that the newest commit on main has checks with these results."""
    newest = {"sha": COMMIT, "html_url": f"https://github.com/o/r/commit/{COMMIT}"}
    fake.on("GET", "/repos/o/r/commits/HEAD", Answer(body=newest))
    runs = [
        {
            "id": number,
            "name": f"Check {number}",
            "status": "completed",
            "conclusion": result,
            "html_url": "",
            "app": None,
        }
        for number, result in enumerate(results)
    ]
    checks = f"/repos/o/r/commits/{COMMIT}"
    set_pages(fake, f"{checks}/check-runs", runs, inside="check_runs")
    set_pages(fake, f"{checks}/statuses", [])


def put_pulls_on_github(fake: FakeGitHub, pulls: list[dict[str, Any]]) -> None:
    """Pretend that a repo has these open pull requests, written by its owner."""
    listed = [
        {
            "id": pull["number"],
            "author_association": "OWNER",
            "draft": False,
            "html_url": f"https://github.com/o/r/pull/{pull['number']}",
        }
        | pull
        for pull in pulls
    ]
    set_pages(fake, PULLS, listed, query="state=open&")


def put_merged_on_github(fake: FakeGitHub, *writers: str) -> None:
    """Pretend that each of these got a pull request merged, after one that wasn't."""
    listed = [{"id": 1, "merged_at": None, "author_association": "OWNER"}]
    listed += [
        {
            "id": number,
            "merged_at": "2026-01-01T00:00:00Z",
            "author_association": writer,
        }
        for number, writer in enumerate(writers, start=2)
    ]
    set_pages(fake, PULLS, listed, query="state=closed&")


def put_issues_on_github(fake: FakeGitHub, issues: list[dict[str, Any]]) -> None:
    """Pretend that a repo has these issues, written by its owner."""
    listed: list[dict[str, Any]] = [
        {
            "id": number,
            "number": number,
            "author_association": "OWNER",
            "html_url": f"https://github.com/o/r/issues/{number}",
        }
        | issue
        for number, issue in enumerate(issues, start=1)
    ]
    set_pages(fake, ISSUES, listed, query=OLDEST_FIRST)
    paused = [
        each
        for each in listed
        if each["state"] == "open" and {"name": "paused"} in (each.get("labels") or [])
    ]
    set_pages(fake, ISSUES, paused, query=PAUSED)
