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
from goblin.github.issues import TRUSTED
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
    still_open = {issue["number"]: issue for issue in work if issue["state"] == "open"}
    loose = []
    for number, issue in still_open.items():
        children = _children(client, repo, issue)
        if ready := [child for child in children if child in still_open]:
            why = f"Issue #{ready[0]} is next in epic #{number}."
            return _build(still_open[ready[0]], why)
        if not children:
            loose.append(number)
    return _outside_epics(still_open, loose)


def _outside_epics(still_open: dict[int, Any], loose: list[int]) -> Task:
    """Return what's left when no epic has an open issue: a loose one, or an epic."""
    if loose:
        why = f"No epic has an open issue, and issue #{loose[0]} is open."
        return _build(still_open[loose[0]], why)
    done = next(iter(still_open))
    return _build(
        still_open[done],
        f"Every issue of epic #{done} is closed, and the epic is still open.",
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
        if pull["author_association"] in TRUSTED and not pull["draft"]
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
