"""Pick what to finish first when work was left halfway.

The order: a red main branch, an open pull request, the next issue in its epic,
then the next epic. Titles stay out of the answer, because they're words from
outside.
"""

import re
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from goblin.github.checks import FAILED, read_checks
from goblin.github.client import Client, GitHubError, pick
from goblin.github.issues import is_trusted
from goblin.github.pages import read_all
from goblin.state.steps import Step

# How an epic lists its issues where GitHub's own sub-issues aren't used.
LISTED = re.compile(r"^[ \t]*[-*] \[[ xX]\] #([1-9][0-9]*)\b", re.MULTILINE)


@dataclass(frozen=True)
class Task:
    """One thing to finish, and its address on GitHub."""

    step: Step
    where: str | None = None


def started_work(client: Client, repo: str) -> Task | None:
    """Return a red main branch or an open pull request, which come first.

    Raises:
        HelperError: GitHub failed, or part of a list is missing.
    """
    return _red_main(client, repo) or _open_pull(client, repo)


def next_issue(client: Client, repo: str, work: list[Any]) -> Task:
    """Return the first open issue of the first epic that isn't finished.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        work: The repo's own issues, in the order they were filed. One is open.

    Raises:
        HelperError: GitHub failed, or part of a list is missing.
    """
    backlog = _Backlog(client, repo, work)
    for number in backlog.issues:
        if found := backlog.first_inside(number, frozenset({number})):
            epic, issue = found
            why = f"Issue #{issue} is next in epic #{epic}."
            return _build(backlog.issues[issue], why)
    return _outside_epics(backlog)


class _Backlog:
    """The open issues, and the ones that each epic among them lists."""

    def __init__(self, client: Client, repo: str, work: list[Any]) -> None:
        """Keep the open ones, in the order they were filed."""
        self.issues = {each["number"]: each for each in work if each["state"] == "open"}
        self._where = (client, repo)
        self._read: dict[int, list[int]] = {}

    def inside(self, number: int) -> list[int]:
        """Return the open issues that an epic lists, asking GitHub only once."""
        if number not in self._read:
            self._read[number] = _children(*self._where, self.issues[number])
        return [child for child in self._read[number] if child in self.issues]

    def is_epic(self, number: int) -> bool:
        """Say whether an issue lists others, open or closed."""
        self.inside(number)
        return bool(self._read[number])

    def first_inside(self, epic: int, seen: frozenset[int]) -> tuple[int, int] | None:
        """Return the first issue to build and its epic, going down into epics.

        Two epics can list each other, so one that was seen on the way is passed.
        """
        for child in self.inside(epic):
            if not self.is_epic(child):
                return epic, child
            if child not in seen and (
                found := self.first_inside(child, seen | {child})
            ):
                return found
        return None


def _outside_epics(backlog: _Backlog) -> Task:
    """Return what's left when no epic has an open issue: a loose one, or an epic."""
    for number, issue in backlog.issues.items():
        if not backlog.is_epic(number):
            why = f"No epic has an open issue, and issue #{number} is open."
            return _build(issue, why)
    # An epic that holds nothing open can be closed. Then the one around it can.
    empty = (number for number in backlog.issues if not backlog.inside(number))
    done = next(empty, next(iter(backlog.issues)))
    return _build(
        backlog.issues[done],
        f"Epic #{done} is open, and no issue in it is.",
        "Check what the epic says done means, write its handoff note and close it.",
    )


def _red_main(client: Client, repo: str) -> Task | None:
    """Return the newest commit on the main branch if its checks failed."""
    try:
        found = client.request("GET", f"/repos/{repo}/commits/HEAD")
    except GitHubError as error:
        # A repo with nothing in it has no commit to be red.
        if error.status == HTTPStatus.CONFLICT:
            return None
        raise
    commit = pick(found, "sha", "html_url")
    if read_checks(client, repo, commit["sha"])["state"] != FAILED:
        return None
    step = Step(
        None,
        "Red main branch",
        "The newest commit on the main branch fails its checks.",
        "Find the cause and fix it before anything else, because every other change "
        "is built on it.",
        "ci-debugging",
    )
    return Task(step, commit["html_url"])


def _open_pull(client: Client, repo: str) -> Task | None:
    """Return the oldest open pull request, leaving out parked ones and strangers'."""
    pulls = [
        pull
        for pull in read_all(client, f"/repos/{repo}/pulls", state="open")
        if is_trusted(pull) and not pull["draft"]
    ]
    if not pulls:
        return None
    oldest = min(pulls, key=lambda pull: int(pull["number"]))
    step = Step(
        None,
        "Open pull request",
        f"Pull request #{oldest['number']} is open.",
        "Finish it before anything new: fix its checks, answer its review, and merge "
        "it when every gate passes.",
        "address-feedback",
    )
    return Task(step, oldest["html_url"])


def _children(client: Client, repo: str, issue: Any) -> list[int]:
    """Return the numbers of an epic's issues in order, or none for an issue."""
    if (issue.get("sub_issues_summary") or {}).get("total"):
        path = f"/repos/{repo}/issues/{issue['number']}/sub_issues"
        return [child["number"] for child in read_all(client, path)]
    return [int(number) for number in LISTED.findall(issue.get("body") or "")]


def _build(issue: Any, why: str, then: str = "") -> Task:
    """Point the build step at one issue."""
    step = Step(
        8,
        "Build",
        why,
        then or "Build it in one small pull request, with a failing test first.",
        "drain-lane",
    )
    return Task(step, issue["html_url"])
