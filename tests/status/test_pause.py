"""A paused app starts nothing new, and loses nothing."""

import json
from typing import Any

import app_status
import pytest

from tests.github.fake import Answer, FakeGitHub
from tests.state.apps import (
    ISSUES,
    PAUSED,
    SCOPED,
    ask,
    put_checks_on_github,
    put_issues_on_github,
    put_on_github,
    put_pulls_on_github,
    refuse,
)
from tests.status.apps import DONE, LAUNCHED, OPEN, App, put_app, sign_in

REPO = "o/r"
LABELS = [{"name": "paused"}]
PAUSE = OPEN | {"labels": LABELS, "body": "<!-- goblin:paused -->\nNothing new."}
STARTED = DONE | {"labels": LABELS, "body": PAUSE["body"]}
STRANGER = {"author_association": "NONE"}


def an_issue(number: int, state: str) -> dict[str, Any]:
    """Return what GitHub sends back about the issue that pauses the app."""
    return {
        "number": number,
        "title": "Paused",
        "state": state,
        "labels": LABELS,
        "html_url": f"https://github.com/o/r/issues/{number}",
    }


def switch(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], command: str
) -> dict[str, Any]:
    """Pause or start the app, and return the answer."""
    assert app_status.main([command, REPO], api=fake.url) == 0
    answer: dict[str, Any] = json.loads(capsys.readouterr().out)
    return answer


def where(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> tuple[str, str]:
    """Return the step the app is on, and the address to work at."""
    answer = ask(capsys, "--repo", REPO, api=fake.url)
    return answer["step"], answer["where"]


def test_a_paused_app_gives_out_no_issue(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """What the first pause writes is what stops the next issue."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [OPEN])
    fake.on("POST", ISSUES, Answer(201, an_issue(2, "open")))

    answer = switch(fake, capsys, "pause")

    url = "https://github.com/o/r/issues/2"
    assert answer == {"repo": REPO, "paused": True, "changed": True, "issue": url}
    ((_, path, made),) = fake.changes()
    assert (path, made["labels"]) == (ISSUES, ["paused"])
    put_issues_on_github(fake, [OPEN, OPEN | made | {"labels": LABELS}])
    assert where(fake, capsys) == ("Paused", url)


def test_work_under_way_gets_finished(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A pause stops only what's new."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [OPEN, PAUSE])
    put_pulls_on_github(fake, [{"number": 7}])
    assert where(fake, capsys)[0] == "Open pull request"

    put_checks_on_github(fake, "failure")
    assert where(fake, capsys)[0] == "Red main branch"


@pytest.mark.parametrize("files", [{}, {"IDEA.md": "x"}])
def test_planning_and_a_rescue_stop_too(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], files: dict[str, str]
) -> None:
    """The next step would be new work as well."""
    put_on_github(fake, files)
    if not files:
        code = {"path": "app.py", "type": "blob", "sha": "ab"}
        tree = Answer(body={"tree": [code]})
        fake.on("GET", "/repos/o/r/git/trees/HEAD", tree)
        assert where(fake, capsys)[0] == "Rescue"
    put_issues_on_github(fake, [PAUSE])

    assert where(fake, capsys)[0] == "Paused"


def test_an_app_paused_before_uses_the_same_issue(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ten pauses shouldn't leave ten issues."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [STARTED | {"title": "Paused", "labels": []}])
    fake.on("GET", f"{ISSUES}/1", Answer(body=an_issue(1, "closed")))
    fake.on("PATCH", f"{ISSUES}/1", Answer(body=an_issue(1, "open")))

    assert switch(fake, capsys, "pause")["changed"] is True
    assert fake.changes() == [
        ("PATCH", f"{ISSUES}/1", {"state": "open", "labels": ["paused"]})
    ]


def test_starting_closes_the_issue(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The app carries on where it was."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [OPEN, PAUSE])
    fake.on("GET", f"{ISSUES}/2", Answer(body=an_issue(2, "open")))
    fake.on("PATCH", f"{ISSUES}/2", Answer(body=an_issue(2, "closed")))

    answer = switch(fake, capsys, "start")

    assert (answer["paused"], answer["changed"]) == (False, True)
    ((_, path, change),) = fake.changes()
    assert (path, change["state"]) == (f"{ISSUES}/2", "closed")
    put_issues_on_github(fake, [OPEN, PAUSE | change])
    assert where(fake, capsys) == ("Build", "https://github.com/o/r/issues/1")


@pytest.mark.parametrize("command, paused", [("pause", True), ("start", False)])
def test_asking_twice_changes_nothing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], command: str, paused: bool
) -> None:
    """It says how the app stands."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [PAUSE] if paused else [STARTED])

    answer = switch(fake, capsys, command)

    assert (answer["paused"], answer["changed"]) == (paused, False)
    assert not fake.changes()


@pytest.mark.parametrize(
    "issue",
    [PAUSE | STRANGER, PAUSE | {"body": "Pause this please"}],
    ids=["stranger", "no marker"],
)
def test_only_the_goblins_own_issue_pauses_an_app(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], issue: dict[str, Any]
) -> None:
    """Anyone can copy the words into a public repo."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [OPEN, issue])

    assert where(fake, capsys)[0] == "Build"


def test_the_issue_is_never_counted_as_work(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Closing it isn't finishing the app, and opening it isn't a task."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [STARTED])

    assert where(fake, capsys)[0] == "Epic"


def test_the_line_says_that_an_app_is_paused(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It asks for nothing until the person starts it again."""
    sign_in(fake, "o/bakery", "o/salon")
    stuck = OPEN | {"labels": [{"name": "blocked"}]}
    put_app(fake, "o/bakery", App(SCOPED, (stuck, PAUSE)))
    put_app(fake, "o/salon", App(LAUNCHED, (DONE, STARTED)))

    assert app_status.main(["show"], api=fake.url) == 0

    bakery, salon = json.loads(capsys.readouterr().out)["apps"]
    assert (bakery["paused"], salon["paused"]) == (True, False)
    assert bakery["line"] == (
        "o/bakery: Build, paused. Open: 1 issue. The main branch passes its checks. "
        "Nothing waits on you."
    )
    assert salon["line"].startswith("o/salon: Use. Nothing is open.")


@pytest.mark.parametrize("command", ["pause", "start"])
def test_an_app_out_of_reach_is_not_called_paused_or_started(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    """The person has to hear that nothing happened."""
    assert app_status.main([command, REPO], api=fake.url) == 3

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Can't reach o/r" in captured.err


def test_not_knowing_whether_an_app_is_paused_gives_no_step(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Going on could start work that the person had stopped."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [OPEN])
    page = f"{ISSUES}?{PAUSED}per_page=100&page=1"
    fake.on("GET", page, Answer(502, {"message": "Bad"}))

    assert "502: Bad" in refuse(capsys, fake)
