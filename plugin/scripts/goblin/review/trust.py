"""Decide which verdict on a pull request counts, if any.

The runs of the review workflow come first and the comments second. A comment
counts only when the newest review of this commit posted it. So nobody can add
a verdict, change one, or delete one to bring an older one back.
"""

from collections.abc import Iterable, Mapping
from operator import itemgetter
from typing import Any, NamedTuple

from goblin.review.verdict import NotAVerdictError, Verdict, read_verdict

REVIEW_WORKFLOW = ".github/workflows/claude-review.yml"
REVIEW_APP = "github-actions[bot]"
REVIEWS_FOR_ONE_COMMIT = 2

NO_REVIEW = "this commit has no review yet"
STILL_RUNNING = "a review of this commit is still running"
NO_VERDICT = "the newest review of this commit left no verdict"
TWO_VERDICTS = "the newest review of this commit has two verdicts"

SOMEONE_ELSE = "someone other than the review app wrote it"
EDITED = "it was edited after it was posted"
OUTDATED = "it's about another commit"
UNKNOWN_RUN = "the run it names isn't a review of this commit"
SUPERSEDED = "a newer review replaced it"
WRONG_TIME = "it was posted after its review ended"
WRONG_ENDING = "its review ended another way"

# As GitHub's REST interface returns them.
Comment = Mapping[str, Any]
Run = Mapping[str, Any]


class Refusal(NamedTuple):
    """A comment that reads as a verdict and doesn't count."""

    comment_id: int
    reason: str


class Finding(NamedTuple):
    """The verdict that counts, or why none does.

    `rerun` is the review run to repeat, once, to get a verdict that counts.
    """

    verdict: Verdict | None
    reason: str = ""
    refusals: tuple[Refusal, ...] = ()
    rerun: int | None = None


def is_review_of(run: Run, commit: str) -> bool:
    """Tell whether a run is a real review of this commit.

    GitHub starts a `workflow_run` workflow from the main branch only, so a
    pull request can't pass off its own workflow as this one.
    """
    return (
        run["path"] == REVIEW_WORKFLOW
        and run["event"] == "workflow_run"
        and run["display_title"] == f"Review of {commit}"
        and run["conclusion"] not in {"skipped", "cancelled"}
    )


def why_not(comment: Comment, verdict: Verdict, newest: Run, known: set[int]) -> str:
    """Return why a comment's verdict doesn't count, or nothing if it does."""
    ending = "failure" if verdict.word == "CHANGES_REQUESTED" else "success"
    posted = comment["created_at"]
    same_repo = verdict.repo == newest["repository"]["full_name"]
    problems = (
        ((comment["user"] or {}).get("login") != REVIEW_APP, SOMEONE_ELSE),
        (f"Review of {verdict.commit}" != newest["display_title"], OUTDATED),
        (not same_repo or verdict.run_id not in known, UNKNOWN_RUN),
        (verdict.run_id != newest["id"], SUPERSEDED),
        (posted < newest["run_started_at"], SUPERSEDED),
        (posted > newest["updated_at"], WRONG_TIME),
        (comment["updated_at"] != posted, EDITED),
        (newest["conclusion"] != ending, WRONG_ENDING),
    )
    return next((reason for is_so, reason in problems if is_so), "")


def sort_comments(
    comments: Iterable[Comment], newest: Run, known: set[int]
) -> tuple[list[Verdict], tuple[Refusal, ...]]:
    """Split the comments that read as verdicts into those that count and the rest."""
    trusted: list[Verdict] = []
    refusals: list[Refusal] = []
    for comment in comments:
        try:
            verdict = read_verdict(comment["body"] or "")
        except NotAVerdictError:
            continue
        if reason := why_not(comment, verdict, newest, known):
            refusals.append(Refusal(comment["id"], reason))
        else:
            trusted.append(verdict)
    return trusted, tuple(refusals)


def why_none(trusted: list[Verdict], refusals: tuple[Refusal, ...]) -> str:
    """Return why the newest review has no single verdict that counts."""
    if trusted:
        return TWO_VERDICTS
    if EDITED in {refusal.reason for refusal in refusals}:
        return EDITED
    return NO_VERDICT


def judge(comments: Iterable[Comment], runs: Iterable[Run], commit: str) -> Finding:
    """Find the verdict that counts for this commit.

    Pass every comment on the pull request and every run of the review
    workflow. A list that's missing a page can hide a newer review.
    """
    reviews = [run for run in runs if is_review_of(run, commit)]
    if not reviews:
        return Finding(None, NO_REVIEW)
    if any(run["status"] != "completed" for run in reviews):
        return Finding(None, STILL_RUNNING)
    newest = max(reviews, key=itemgetter("run_started_at", "id"))
    known = {run["id"] for run in reviews}

    trusted, refusals = sort_comments(comments, newest, known)
    if len(trusted) == 1:
        return Finding(trusted[0], refusals=refusals)
    spent = sum(run["run_attempt"] for run in reviews)
    rerun = newest["id"] if spent < REVIEWS_FOR_ONE_COMMIT else None
    return Finding(None, why_none(trusted, refusals), refusals, rerun)
