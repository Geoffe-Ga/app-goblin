"""A finished epic adds one line of numbers to the person's private repo, once."""

import base64
import json
from typing import Any

import forecast
import pytest
from goblin.github.client import Client
from goblin.scope.history import Took, read_history

from tests.github.conftest import fake_github, key
from tests.github.fake import Answer, FakeGitHub, set_pages
from tests.review.test_trust import comment as verdict
from tests.scope import finished
from tests.scope.finished import (
    ENDED,
    FILE,
    MIDDLE,
    STARTED,
    TOOK,
    check,
    child,
    pull,
    put_checks,
    put_children,
    put_history,
    put_pulls,
)
from tests.status.apps import HOME, put_repo

__all__ = ["fake_github", "key"]

LINE = json.dumps(TOOK) + "\n"
OTHER = LINE.replace('"epic": 1', '"epic": 4')
# Parts that no epic can have.
WRONG: list[tuple[str, Any]] = [
    ("size", 0),
    ("size", True),
    ("size", 2.5),
    ("checks", -1),
    ("reviews", "3"),
    ("days", 0),
    ("days", "1.5"),
    ("days", True),
    ("days", float("nan")),
    ("days", float("inf")),
]


@pytest.fixture(name="github")
def github_with_a_finished_epic(fake: FakeGitHub, _key: None) -> FakeGitHub:
    """Epic 1 is done, and nothing was saved yet."""
    finished.finish_an_epic(fake)
    return fake


def record(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> Any:
    """Save what the epic took, and return the answer."""
    assert forecast.main(["record", "o/r", "1"], api=fake.url) == 0
    return json.loads(capsys.readouterr().out)


def refuse(fake: FakeGitHub, capsys: pytest.CaptureFixture[str], code: int = 1) -> str:
    """Try to save it where that can't work, and return what the script says."""
    assert forecast.main(["record", "o/r", "1"], api=fake.url) == code
    captured = capsys.readouterr()
    assert captured.out == ""
    assert not fake.changes()
    return captured.err


def saved(fake: FakeGitHub) -> str:
    """Return the whole file that was saved."""
    (change,) = fake.changes()
    assert change[:2] == ("PUT", FILE)
    return base64.b64decode(change[2]["content"]).decode()


def test_a_finished_epic_adds_one_line(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It goes under the ones that are there, and they stay as they are."""
    put_history(github, OTHER)

    answer = record(github, capsys)

    assert answer == TOOK | {"list": "o/app-goblin-apps", "added": True}
    assert saved(github) == OTHER + LINE
    assert github.changes()[0][2]["sha"] == "old"


def test_saving_it_again_changes_nothing(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """What was saved first stays, even when GitHub counts more today."""
    first = TOOK | {"checks": 2}
    put_history(github, json.dumps(first) + "\n")

    answer = record(github, capsys)

    assert answer == first | {"list": "o/app-goblin-apps", "added": False}
    assert not github.changes()


def test_the_same_number_in_another_app_is_another_epic(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every app has an epic with a low number."""
    elsewhere = LINE.replace('"repo": 7', '"repo": 8')
    put_history(github, elsewhere.rstrip("\n"))

    assert record(github, capsys)["added"] is True
    assert saved(github) == elsewhere + LINE


def test_no_word_from_the_app_is_saved(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file tells nobody what the person builds, and neither does the commit."""
    put_children(github, child(2, title="Secret plan"), child(3))

    record(github, capsys)

    held = json.loads(saved(github))
    assert {*held} == {*TOOK}
    assert all(isinstance(part, int | float) for part in held.values())
    assert github.changes()[0][2]["message"] == "Add what an epic took"


def test_an_epic_with_an_open_issue_is_not_saved(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Half an epic would make the next one look small."""
    put_children(github, child(2), child(3, state="open"), child(5, state="open"))

    said = refuse(github, capsys)

    assert said == "Epic #1 isn't finished. Still open: #3, #5.\n"


def test_an_epic_without_issues_is_not_saved(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The number may belong to a plain issue."""
    put_children(github)

    assert "#1 has no issues linked to it" in refuse(github, capsys)


@pytest.mark.parametrize(
    "changes",
    [
        {"merged_at": None},
        {"body": "Closes #9"},
        {"body": "Closes o/other#2"},
        {"author_association": "NONE"},
    ],
    ids=["not merged", "another issue", "another repo", "a stranger's"],
)
def test_only_a_merged_pull_request_for_the_epic_counts(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str], changes: dict[str, Any]
) -> None:
    """Anything else would add time that the epic didn't take."""
    put_pulls(github, pull(11, 2, **changes))

    assert "No merged pull request closes an issue" in refuse(github, capsys)


def test_a_dropped_issue_is_no_work(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Neither is one that was closed because it was done already."""
    dropped = child(5, state_reason="not_planned")
    put_children(github, child(2), child(3), child(4), dropped)
    second = {"created_at": MIDDLE, "merged_at": ENDED}
    later = {"merged_at": "2026-02-01T00:00:00Z"}
    put_pulls(github, pull(11, 2), pull(12, 3, **second), pull(13, 5, **later))

    answer = record(github, capsys)

    assert (answer["size"], answer["days"]) == (2, 1.5)


def test_an_epic_that_took_a_moment_still_took_time(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no time at all, nothing could be worked out from it."""
    put_children(github, child(2))
    put_pulls(github, pull(11, 2, merged_at=STARTED))

    assert record(github, capsys)["days"] == 0.001


def test_only_the_checks_on_the_pull_request_count(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A branch's name can be used twice, and GitHub drops a filter it can't read."""
    put_checks(
        github,
        "lane/2",
        check(1, "lane/2", "2025-12-31T23:59:59Z"),
        check(2, "lane/2", STARTED),
        check(3, "lane/2", MIDDLE),
        check(4, "lane/2", ENDED),
        check(5, "main", STARTED),
    )

    assert record(github, capsys)["checks"] == 3


def test_only_the_reviewers_verdicts_are_reviews(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """People talk under a pull request too, and can copy a verdict."""
    talk = [
        verdict(id=1),
        verdict(id=2, user={"login": "someone"}),
        verdict(id=3, user=None),
        verdict(id=4, body=None),
        verdict(id=5, body="Thanks!"),
    ]
    set_pages(github, "/repos/o/r/issues/11/comments", talk)

    assert record(github, capsys)["reviews"] == 2


@pytest.mark.parametrize(
    "line",
    [
        "{",
        "[]",
        "{}",
        "",
        json.dumps(TOOK | {"title": "Secret plan"}),
        *(json.dumps(TOOK | {name: wrong}) for name, wrong in WRONG),
        pytest.param("[" * 200_000, id="nested"),
    ],
)
def test_a_damaged_history_is_never_written_over(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    """Guessing at a line would bend every forecast after it."""
    put_history(github, f"{LINE}{line}\n{OTHER}")

    assert "Line 2 of epics.jsonl in o/app-goblin-apps" in refuse(github, capsys)


def test_a_public_repo_never_gets_the_history(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says how much somebody builds, and when."""
    put_repo(github, "o/app-goblin-apps", private=False)

    assert "o/app-goblin-apps is public" in refuse(github, capsys)
    with pytest.raises(Exception, match="is public"):
        read_history(Client("k", github.url))


def test_an_app_out_of_reach_is_not_an_epic_without_work(
    github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub answers both the same way."""
    github.on("GET", "/repos/o/r", Answer(404, {"message": "Not Found"}))
    github.on("GET", finished.EPIC, Answer(404, {"message": "Not Found"}))

    assert "Can't reach o/r" in refuse(github, capsys, 3)


def test_the_history_is_read_oldest_first(github: FakeGitHub) -> None:
    """Every app's epics are in it."""
    client = Client("k", github.url)
    assert not read_history(client)

    put_history(github, LINE + OTHER)

    one = Took(repo=7, epic=1, size=2, days=1.5, checks=3, reviews=3)
    assert [each.epic for each in read_history(client)] == [1, 4]
    assert read_history(client)[0] == one


def test_a_private_repo_out_of_reach_has_no_empty_history(github: FakeGitHub) -> None:
    """The caller decides what to do without one."""
    del github.answers["GET", HOME]

    with pytest.raises(Exception, match="Can't reach o/app-goblin-apps"):
        read_history(Client("k", github.url))


def test_the_script_needs_a_key(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without one, GitHub would answer as if the app were missing."""
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    assert "No GitHub key" in refuse(fake, capsys)
