"""Say which step the lane is on, from what GitHub shows and nothing else.

A thread can stop at any moment, and the next one has only GitHub to go by.
Titles stay out of the answer, because they're words from outside.
"""

from typing import Any, NamedTuple

from goblin import limits
from goblin.epic import picker
from goblin.gate.decide import decide
from goblin.gate.parts import NO, NOT_CHECKED, YES
from goblin.gate.rules import NO_WORKFLOW
from goblin.gate.verdict_rule import ASKS_FOR_CHANGES, NOT_FILED, NOT_INSTALLED
from goblin.github.checks import FAILED, PASSED, PENDING, SKIPPED, read_checks
from goblin.github.client import Client
from goblin.github.pulls import list_threads, read_pull
from goblin.lane.checkpoint import find_started
from goblin.lane.park import count_failed_rounds
from goblin.lane.rules import find_builds
from goblin.state.resume import red_main

# The review shows its verdict as a check too, and rule 3 reads the verdict itself.
REVIEW = "Claude review"
ISSUE, CHECKS, VERDICT, CONFLICTS, RISK, GUARDED = range(1, 7)
UNFILED = NOT_FILED.partition("{")[0]

THEN = {
    "paused": "Say that the app is paused, and begin nothing before the person starts "
    "it again.",
    "fix main": "Find the cause with the ci-debugging skill. File one issue that says "
    "what broke, and build that one first.",
    "build": 'Run "start" to get its branch, with any work that was saved. Check that '
    "the issue is still true, write a failing test, build it, and run every check "
    "here. Then push, and open its pull request.",
    "fix": "Fix all of it here, run every check here, and push once.",
    "answer": "Answer each comment in its own thread. If one needs a change, make "
    "every change first and push once.",
    "wait": "Wait for GitHub with the await-claude-review skill. Don't look again in a "
    "loop.",
    "park": "Put it aside with what was tried, tell the person, and go on with the "
    "next issue.",
    "ask": "Put it aside for the person, tell them what waits and why, and go on with "
    "the next issue. Only their own yes in chat can merge it.",
    "merge": "Merge it through the gate.",
    "stuck": "Tell the person what each one waits for, and ask about the first.",
    "hand over": 'Check what the epic says done means, and run "hand-over" with a note '
    "for the next thread.",
}


def look(
    client: Client, repo: str, epic: int | None = None, message: str | None = None
) -> dict[str, Any]:
    """Return the lane's step, why it's that one, and what to do.

    An open pull request comes before anything new.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        epic: Take the next issue from this epic only.
        message: The person's yes to the epic, which the caller read in chat. Without
            it, every risky change waits for them.

    Raises:
        HelperError: GitHub failed, or part of a list is missing.
    """
    if builds := find_builds(client, repo):
        return look_at_pull(client, repo, builds[0], message)
    answer = picker.pick(client, repo, epic)
    if answer["why"] == picker.PAUSED:
        return _say("paused", answer["why"])
    if broken := red_main(client, repo):
        return _say("fix main", broken.step.why, url=broken.where)
    found = {name: answer[name] for name in ("url", "epic", "skipped", "not_agreed")}
    if answer["next"]:
        issue = answer["next"]
        started = find_started(client, repo, issue)
        why = f"{started} holds work on it already." if started else answer["why"]
        why = f"Issue #{issue} is next. {why}"
        return _say("build", why, issue=issue, started=started, **found)
    step = "stuck" if answer["skipped"] else "hand over"
    return _say(step, answer["why"], **found)


def look_at_pull(
    client: Client, repo: str, build: dict[str, Any], message: str | None = None
) -> dict[str, Any]:
    """Return the step that one open pull request is on.

    Raises:
        HelperError: GitHub failed, or part of a list is missing.
    """
    number = build["number"]
    answer = decide(client, repo, number, message=message)
    pull = read_pull(client, repo, number)
    checks, review = _read_states(client, repo, answer["commit"])
    threads = list_threads(client, repo, number)
    waiting = [thread["id"] for thread in threads if not thread["answered"]]
    seen = Seen(
        {rule["rule"]: rule for rule in answer["rules"] if rule["answer"] != YES},
        checks,
        # GitHub says null while it still counts. That's a wait, because the gate's rule
        # on conflicts answers that it couldn't check.
        has_conflict=pull["mergeable"] is False,
        has_question=bool(waiting),
    )
    step, rules = _judge(seen)
    reasons = [seen.why(rule) for rule in rules]
    # This asks GitHub three more things. Only a round that failed needs them.
    if step == "fix" and count_failed_rounds(client, repo, build) >= limits.TRIES:
        step, reasons = "park", [f"{limits.TRIES} rounds failed.", *reasons]
    why = " ".join(reasons or ["Every rule for merging it agrees."])
    return _say(
        step,
        f"Pull request #{number} is open. {why}",
        # The same reasons one by one, to show the person as a list.
        reasons=reasons,
        issue=build["closes"][0],
        pull_request=number,
        commit=answer["commit"],
        url=build["url"],
        unanswered=waiting,
        # A push now would throw away what GitHub is still working on.
        running=step == "wait" and not review & {FAILED, PASSED},
    )


def _read_states(
    client: Client, repo: str, commit: str
) -> tuple[frozenset[str], frozenset[str]]:
    """Return the states of the checks on a commit, and those of its review."""
    checks = read_checks(client, repo, commit)["checks"]
    review = [check for check in checks if check["name"] == REVIEW]
    others = [check for check in checks if check["name"] != REVIEW]
    return (
        frozenset(check["state"] for check in others),
        frozenset(check["state"] for check in review),
    )


class Seen(NamedTuple):
    """What GitHub shows about a pull request at one commit."""

    # The merge rules that didn't say yes, by their number.
    refused: dict[int, dict[str, Any]]
    # The states of every check but the review.
    checks: frozenset[str]
    has_conflict: bool
    has_question: bool

    def why(self, rule: int) -> str:
        """Return the reason that a rule refused, or nothing if it didn't."""
        return str(self.refused[rule]["reason"]) if rule in self.refused else ""


def _judge(seen: Seen) -> tuple[str, list[int]]:
    """Pick the step, and the merge rules whose refusal led to it.

    What needs a push comes first, and what needs the person comes last, so nobody is
    asked about a change that still fails. An issue that can't carry a merge is the
    exception, because then all the other work is for nothing.
    """
    if seen.refused.get(ISSUE, {}).get("answer") == NO:
        return "ask", [ISSUE]
    if to_fix := _find_what_to_fix(seen):
        return "fix", to_fix
    if seen.has_question:
        return "answer", [CONFLICTS]
    if to_wait_for := _find_what_to_wait_for(seen):
        return "wait", to_wait_for
    if others := {*seen.refused} - ({VERDICT} if _is_unfiled(seen) else set()):
        return "ask", sorted(others)
    return "merge", []


def _find_what_to_fix(seen: Seen) -> list[int]:
    """Return the rules that only a push can satisfy, all of them at once.

    While a check still runs there may be more to fix, so nothing is named yet.
    """
    if PENDING in seen.checks:
        return []
    needs_push = {
        CHECKS: bool(seen.checks & {FAILED, SKIPPED}),
        VERDICT: seen.why(VERDICT) == ASKS_FOR_CHANGES,
        CONFLICTS: seen.has_conflict,
    }
    return [rule for rule, is_so in needs_push.items() if is_so]


def _find_what_to_wait_for(seen: Seen) -> list[int]:
    """Return the rules that GitHub has to answer first."""
    waits = {rule for rule, no in seen.refused.items() if no["answer"] == NOT_CHECKED}
    # Without these two, no check and no review will ever come.
    if CHECKS in seen.refused and seen.why(CHECKS) != NO_WORKFLOW:
        waits.add(CHECKS)
    if VERDICT in seen.refused and seen.why(VERDICT) != NOT_INSTALLED:
        waits.add(VERDICT)
    return sorted(waits - ({VERDICT} if _is_unfiled(seen) else set()))


def _is_unfiled(seen: Seen) -> bool:
    """Say whether the review agrees, and only its suggestions wait to be filed."""
    return seen.why(VERDICT).startswith(UNFILED)


def _say(step: str, why: str, **found: Any) -> dict[str, Any]:
    """Put an answer together."""
    return {"step": step, "why": why, "do": THEN[step]} | found
