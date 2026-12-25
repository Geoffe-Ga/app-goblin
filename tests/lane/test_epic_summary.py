"""At the end of an epic, the person hears what it used, and what nobody can know."""

from typing import Any

import pytest
from goblin.github.client import Client, HelperError
from goblin.lane.epic_summary import CLAUDE, sum_up

from tests.github.conftest import fake_github, key
from tests.github.fake import Answer, FakeGitHub
from tests.scope import finished
from tests.scope.finished import (
    MIDDLE,
    STARTED,
    check,
    child,
    pull,
    put_checks,
    put_children,
    put_pulls,
)

__all__ = ["fake_github", "key"]

BROKEN = Answer(502, {"message": "Bad"})
RUNS = "/repos/o/r/actions/runs?branch=lane%2F2&event=pull_request&per_page=100&page=1"
TALK = "/repos/o/r/issues/12/comments?per_page=100&page=1"


@pytest.fixture(name="github")
def github_with_a_finished_epic(fake: FakeGitHub, _key: None) -> FakeGitHub:
    """Epic 1 is done: two issues, a day and a half, three checks, three reviews."""
    finished.finish_an_epic(fake)
    return fake


def summary(fake: FakeGitHub) -> dict[str, Any]:
    """Sum up epic 1."""
    return sum_up(Client("k", fake.url), "o/r", 1)


def test_it_says_what_the_epic_used(github: FakeGitHub) -> None:
    """Issues, days, checks and reviews are counted. Claude's part never is."""
    assert summary(github) == {
        "issues": 2,
        "days": 1.5,
        "checks": 3,
        "reviews": 3,
        "claude_usage": "unknown",
        "unread": [],
        "text": "Epic #1 took 2 issues and 1.5 days, from its first pull request to "
        "its last merge. The checks ran 3 times, and Claude reviewed 3 times. How much "
        "of the Claude plan it used isn't known, because App Goblin can't read that. "
        "The person can see it in Claude, under Settings, then Usage.",
    }
    assert not github.changes()


def test_what_could_not_be_read_is_named(github: FakeGitHub) -> None:
    """The rest still counts, and nothing is made up for the missing part."""
    github.on("GET", RUNS, BROKEN)
    github.on("GET", TALK, BROKEN)

    found = summary(github)

    assert found["unread"] == ["the checks of #11", "the reviews of #12"]
    assert (found["checks"], found["reviews"]) == (1, 2)
    assert (
        "The checks ran once, and Claude reviewed 2 times. GitHub didn't give the "
        "checks of #11 and the reviews of #12, so there may be more than this counts. "
        f"{CLAUDE}"
    ) in found["text"]


@pytest.mark.parametrize(
    ("merged", "said"),
    [
        (STARTED, "less than an hour"),
        ("2026-01-01T01:00:00Z", "1 hour"),
        (MIDDLE, "12 hours"),
        ("2026-01-02T00:00:00Z", "1 day"),
        ("2026-01-02T06:00:00Z", "1.2 days"),
        ("2026-01-11T00:00:00Z", "10 days"),
    ],
)
def test_the_time_is_said_the_way_people_do(
    github: FakeGitHub, merged: str, said: str
) -> None:
    """Nobody says 0.001 days."""
    put_children(github, child(2))
    put_pulls(github, pull(11, 2, merged_at=merged))

    assert f"took 1 issue and {said}, from" in summary(github)["text"]


def test_nothing_ran_and_that_is_said(github: FakeGitHub) -> None:
    """Zero is an answer. It isn't the same as a list that couldn't be read."""
    put_checks(github, "lane/2", check(1, "main", STARTED))
    put_children(github, child(2))
    put_pulls(github, pull(11, 2))

    found = summary(github)

    assert (found["checks"], found["unread"]) == (0, [])
    assert "The checks ran 0 times" in found["text"]


def test_an_epic_that_is_still_open_has_no_sum(github: FakeGitHub) -> None:
    """Half an epic would look cheap."""
    put_children(github, child(2), child(3, state="open"))

    with pytest.raises(HelperError, match="Still open: #3"):
        summary(github)
