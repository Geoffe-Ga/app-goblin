"""Only the reviewer's newest, unedited verdict on this commit counts."""

from typing import Any

import pytest
from goblin.review.trust import (
    EDITED,
    NO_REVIEW,
    NO_VERDICT,
    OUTDATED,
    SOMEONE_ELSE,
    STILL_RUNNING,
    SUPERSEDED,
    TWO_VERDICTS,
    UNKNOWN_RUN,
    WRONG_ENDING,
    WRONG_TIME,
    Finding,
    judge,
)
from verdict import build_comment

COMMIT = "ab" * 20
OLD_COMMIT = "cd" * 20
START, POSTED, END, LATER = (f"2026-01-01T00:0{n}:00Z" for n in range(4))


def run(**changes: Any) -> dict[str, Any]:
    """Return a finished review of COMMIT, as GitHub describes a run."""
    return {
        "id": 12,
        "path": ".github/workflows/claude-review.yml",
        "event": "workflow_run",
        "display_title": f"Review of {COMMIT}",
        "repository": {"full_name": "o/r"},
        "status": "completed",
        "conclusion": "success",
        "run_attempt": 1,
        "run_started_at": START,
        "updated_at": END,
    } | changes


def comment(
    word: str = "LGTM", commit: str = COMMIT, run_id: int = 12, **changes: Any
) -> dict[str, Any]:
    """Return the comment that run posts, as GitHub describes a comment."""
    fields = {"verdict": word, "reason": "It works.", "review": "Clear."}
    link = f"https://github.com/o/r/actions/runs/{run_id}"
    return {
        "id": 1,
        "user": {"login": "github-actions[bot]"},
        "body": build_comment(fields, commit, link),
        "created_at": POSTED,
        "updated_at": POSTED,
    } | changes


def reasons(finding: Finding) -> list[str]:
    """Return why each refused comment was refused."""
    return [refusal.reason for refusal in finding.refusals]


@pytest.mark.parametrize(
    "word, ending",
    [("LGTM", "success"), ("COMMENTS", "success"), ("CHANGES_REQUESTED", "failure")],
)
def test_the_newest_real_verdict_is_trusted(word: str, ending: str) -> None:
    """Each of the three words counts when everything about it fits."""
    finding = judge([comment(word)], [run(conclusion=ending)], COMMIT)

    assert finding.verdict is not None
    assert (finding.verdict.word, finding.verdict.commit) == (word, COMMIT)
    assert (finding.reason, finding.refusals, finding.rerun) == ("", (), None)


@pytest.mark.parametrize(
    "bad, reason",
    [
        (comment(user={"login": "someone"}), SOMEONE_ELSE),
        (comment(user=None), SOMEONE_ELSE),
        (comment(updated_at=LATER), EDITED),
        (comment(commit=OLD_COMMIT), OUTDATED),
        (comment(run_id=99), UNKNOWN_RUN),
        (comment("CHANGES_REQUESTED"), WRONG_ENDING),
        (comment(created_at=LATER, updated_at=LATER), WRONG_TIME),
    ],
)
def test_anything_else_is_refused_with_its_reason(
    bad: dict[str, Any], reason: str
) -> None:
    """A verdict that doesn't count alone, and doesn't hide the real one."""
    alone = judge([bad], [run()], COMMIT)
    beside = judge([comment(), bad], [run()], COMMIT)

    assert alone.verdict is None
    assert reasons(alone) == [reason]
    assert beside.verdict is not None
    assert reasons(beside) == [reason]


def test_a_newer_review_replaces_an_older_one() -> None:
    """A second look can change the answer."""
    runs = [
        run(run_started_at="2025-12-31T00:00:00Z", updated_at=START),
        run(id=13, conclusion="failure"),
    ]
    old = comment(created_at="2025-12-31T00:01:00Z", updated_at="2025-12-31T00:01:00Z")
    new = comment("CHANGES_REQUESTED", run_id=13)

    finding = judge([old, new], runs, COMMIT)

    assert finding.verdict is not None
    assert finding.verdict.word == "CHANGES_REQUESTED"
    assert reasons(finding) == [SUPERSEDED]


def test_a_repeated_run_replaces_its_own_first_verdict() -> None:
    """A re-run keeps its number, so the time tells the two verdicts apart."""
    first = comment(created_at="2025-12-31T00:01:00Z", updated_at=LATER)
    second = comment("CHANGES_REQUESTED")

    finding = judge([first, second], [run(run_attempt=2, conclusion="failure")], COMMIT)

    assert finding.verdict is not None
    assert finding.verdict.word == "CHANGES_REQUESTED"
    assert len(finding.refusals) == 1


def test_an_older_verdict_never_stands_in_for_a_missing_newer_one() -> None:
    """Deleting the newest verdict can't bring the one before it back."""
    old = comment(created_at="2025-12-31T00:01:00Z", updated_at="2025-12-31T00:01:00Z")
    runs = [
        run(run_started_at="2025-12-31T00:00:00Z", updated_at=START),
        run(id=13, conclusion="failure"),
    ]

    finding = judge([old], runs, COMMIT)

    assert finding.verdict is None
    assert finding.reason == NO_VERDICT


def test_two_verdicts_from_one_run_are_both_refused() -> None:
    """A run posts one verdict, so with two nobody can say which is real."""
    finding = judge([comment("LGTM"), comment("COMMENTS")], [run()], COMMIT)

    assert finding.verdict is None
    assert finding.reason == TWO_VERDICTS


def test_an_edited_verdict_asks_for_one_fresh_review() -> None:
    """An edit can't block a pull request for good."""
    edited = comment(updated_at=LATER)

    finding = judge([edited], [run()], COMMIT)

    assert (finding.reason, finding.rerun) == (EDITED, 12)


@pytest.mark.parametrize(
    "runs",
    [
        [run(run_attempt=2)],
        [run(id=11, run_started_at="2025-12-31T00:00:00Z"), run()],
    ],
)
def test_a_second_edit_asks_for_nothing(runs: list[dict[str, Any]]) -> None:
    """One fresh review for each commit, so this can't loop."""
    finding = judge([comment(updated_at=LATER)], runs, COMMIT)

    assert (finding.reason, finding.rerun) == (EDITED, None)


def test_a_review_that_left_no_verdict_is_asked_for_once_more() -> None:
    """A review can stop early, for example before the token is saved."""
    finding = judge([], [run()], COMMIT)

    assert (finding.reason, finding.rerun) == (NO_VERDICT, 12)


@pytest.mark.parametrize("status", ["queued", "in_progress", "waiting"])
def test_a_running_review_is_waited_for(status: str) -> None:
    """An earlier verdict doesn't count while a newer review is on its way."""
    running = run(id=13, status=status, conclusion=None, run_started_at=LATER)

    finding = judge([comment()], [run(), running], COMMIT)

    assert finding.verdict is None
    assert (finding.reason, finding.rerun) == (STILL_RUNNING, None)


@pytest.mark.parametrize(
    "other",
    [
        {"display_title": f"Review of {OLD_COMMIT}"},
        {"path": ".github/workflows/other.yml"},
        {"event": "pull_request"},
        {"conclusion": "skipped"},
        {"conclusion": "cancelled"},
    ],
)
def test_only_real_reviews_of_this_commit_count(other: dict[str, Any]) -> None:
    """A look-alike workflow can't vouch for a verdict."""
    finding = judge([comment()], [run(**other)], COMMIT)

    assert finding.verdict is None
    assert (finding.reason, finding.rerun) == (NO_REVIEW, None)


def test_a_run_from_another_repo_does_not_count() -> None:
    """Run numbers are only looked up here."""
    finding = judge([comment()], [run(repository={"full_name": "x/r"})], COMMIT)

    assert reasons(finding) == [UNKNOWN_RUN]


def test_ordinary_comments_are_passed_over() -> None:
    """People can talk about an LGTM without being refused one."""
    talk = comment(user={"login": "someone"}, body="LGTM!")
    empty = comment(body=None)

    finding = judge([talk, empty, comment()], [run()], COMMIT)

    assert finding.verdict is not None
    assert finding.refusals == ()
