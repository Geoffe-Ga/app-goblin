"""Put work aside when it can't go on, so the lane is free for the next issue.

That's after too many failed rounds, or when only the person can decide. The pull
request becomes a draft, its issue gets a label that the picker passes over, and a
comment says what was tried. The branch keeps the work.
"""

from enum import Enum
from typing import Any

from goblin import limits
from goblin.epic.ready import BLOCKED
from goblin.github.client import Client
from goblin.github.issues import (
    MARKER,
    add_comment,
    describe,
    edit_issue,
    ensure_label,
    is_trusted,
    read_issue,
)
from goblin.github.pages import read_all
from goblin.github.pulls import set_draft
from goblin.lane.rules import RefusedError, find_builds, find_parked, refuse_new_work
from goblin.review.trust import REVIEW_APP
from goblin.review.verdict import NotAVerdictError, read_verdict
from goblin.safety.secrets import find_secrets

LABEL = {
    "name": BLOCKED,
    "color": "b60205",
    "description": "Put aside until the person decides",
}
PARKED = MARKER.partition("{")[0] + "parked-"
WORK = "The work so far is in #{number}, which is a draft now."
COMMENT = """\
{marker}
**{why}**

{words}

{work}

Issues that build on this one wait too, and everything else goes on."""
# How GitHub calls a run that didn't pass. One that was replaced is "cancelled".
FAILURES = frozenset({"failure", "timed_out", "startup_failure"})
TOO_EARLY = (
    "Only {} of {} rounds failed so far, so fix what the last one found and push again."
)
NO_WORDS = "Say what was tried, or what the person has to decide."
LEAKS = "The text holds {}. Leave it out, because others can read it."
NOT_OPEN = "#{} isn't an open pull request that builds an issue."
NOT_PARKED = "The lane put nothing aside for #{}, or it isn't open anymore."


class Why(Enum):
    """What an issue is put aside for."""

    TRIES = "tries"
    PERSON = "person"


SAID = {
    Why.TRIES: "Put aside after {} failed rounds.",
    Why.PERSON: "Put aside until you decide.",
}


def count_failed_rounds(client: Client, repo: str, pull: dict[str, Any]) -> int:
    """Count the commits that the checks or the review sent back.

    After the person took a decision, the count starts over.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        pull: The pull request, as `find_builds` gives it.

    Raises:
        HelperError: GitHub failed, or part of a list is missing.
    """
    since = max(
        (
            comment["created_at"]
            for issue in pull["closes"]
            for comment in _find_notes(client, repo, issue)
        ),
        default="",
    )
    runs = read_all(
        client,
        f"/repos/{repo}/actions/runs",
        inside="workflow_runs",
        branch=pull["branch"],
        event="pull_request",
    )
    failed = {
        run["head_sha"]
        for run in runs
        if run["head_branch"] == pull["branch"]
        and run["conclusion"] in FAILURES
        and run["created_at"] > since
    }
    for comment in _read_talk(client, repo, pull["number"]):
        if comment["created_at"] > since:
            failed |= _sent_back(comment)
    return len(failed)


def park(
    client: Client, repo: str, number: int, why: Why, words: str
) -> dict[str, Any]:
    """Put a pull request and its issue aside, and say on the issue why.

    The draft comes last. Until then the lane still sees the pull request, so a thread
    that stops halfway is sent back here.

    Raises:
        RefusedError: It isn't the lane's, it still has tries left, or
            the text can't be posted.
        HelperError: GitHub failed, or can't make a draft here.
    """
    pull = next(
        (each for each in find_builds(client, repo) if each["number"] == number), None
    )
    if not pull:
        raise RefusedError(NOT_OPEN.format(number))
    if why is Why.TRIES:
        _refuse_early(client, repo, pull)
    _refuse_words(words)
    ensure_label(client, repo, LABEL)
    marker = f"{PARKED}{pull['commit'][:12]} -->"
    body = COMMENT.format(
        marker=marker,
        why=SAID[why].format(limits.TRIES),
        words=words.strip(),
        work=WORK.format(number=number),
    )
    for issue in pull["closes"]:
        _set_label(client, repo, issue, blocked=True)
        notes = _find_notes(client, repo, issue)
        if not any(marker in note["body"].splitlines() for note in notes):
            add_comment(client, repo, issue, body)
    set_draft(client, repo, number, draft=True)
    return {"parked": number, "issues": pull["closes"]}


def unpark(client: Client, repo: str, issue: int) -> dict[str, Any]:
    """Go on with an issue that was put aside, once the person decided.

    Raises:
        RefusedError: Another one is under way, the app is paused, or nothing was put
            aside for this issue.
        HelperError: GitHub failed, or can't turn the draft back here.
    """
    refuse_new_work(client, repo, issue)
    builds = [each for each in find_builds(client, repo) if issue in each["closes"]]
    said = "\n".join(note["body"] for note in _find_notes(client, repo, issue))
    # A draft without such a note is the person's own, and stays the way it is.
    ours = [
        pull["number"]
        for pull in (*builds, *find_parked(client, repo, issue))
        if WORK.format(number=pull["number"]) in said.splitlines()
    ]
    if not ours:
        raise RefusedError(NOT_PARKED.format(issue))
    number = ours[0]
    set_draft(client, repo, number, draft=False)
    _set_label(client, repo, issue, blocked=False)
    return {"issue": issue, "pull_request": number}


def _refuse_early(client: Client, repo: str, pull: dict[str, Any]) -> None:
    """Stop when the issue still has tries left."""
    rounds = count_failed_rounds(client, repo, pull)
    if rounds < limits.TRIES:
        raise RefusedError(TOO_EARLY.format(rounds, limits.TRIES))


def _refuse_words(words: str) -> None:
    """Stop when there's nothing to post, or when it holds a key."""
    if not words.strip():
        raise RefusedError(NO_WORDS)
    if secret := next(find_secrets(words), None):
        raise RefusedError(LEAKS.format(secret.kind))


def _set_label(client: Client, repo: str, issue: int, *, blocked: bool) -> None:
    """Put the label on an issue or take it off, and leave the others."""
    names = describe(read_issue(client, repo, issue))["labels"]
    kept = [name for name in names if name.lower() != BLOCKED]
    wanted = [*kept, BLOCKED] if blocked else kept
    if len(wanted) != len(names):
        edit_issue(client, repo, issue, {"labels": wanted})


def _read_talk(client: Client, repo: str, number: int) -> list[Any]:
    """Return what was said under an issue or a pull request."""
    return read_all(client, f"/repos/{repo}/issues/{number}/comments")


def _find_notes(client: Client, repo: str, issue: int) -> list[Any]:
    """Return the comments that put an issue aside. A stranger's doesn't count."""
    return [
        comment
        for comment in _read_talk(client, repo, issue)
        if is_trusted(comment) and (comment["body"] or "").startswith(PARKED)
    ]


def _sent_back(comment: Any) -> set[str]:
    """Return the commit that a review sent back in this comment, if it's one."""
    if (comment["user"] or {}).get("login") != REVIEW_APP:
        return set()
    try:
        verdict = read_verdict(comment["body"] or "")
    except NotAVerdictError:
        return set()
    return {verdict.commit} if verdict.word == "CHANGES_REQUESTED" else set()
