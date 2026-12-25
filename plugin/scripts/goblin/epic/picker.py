"""Pick the next issue to build: open, agreed to, and waiting for nothing."""

from collections.abc import Iterator
from typing import Any

from goblin.github.client import Client, HelperError
from goblin.github.issues import list_issues
from goblin.state.github_state import is_pause_issue, is_work
from goblin.state.resume import Backlog
from goblin.status.pause import read_pause

PAUSED = "The app is paused, so nothing new starts."
ALL_DONE = "No issue here is open."
ALL_WAIT = "Every open issue here is blocked or waits for another one."
READY = "It's the first open one, and it waits for nothing."


class NotAnEpicError(HelperError):
    """The number doesn't belong to an epic that's open."""

    def __init__(self, number: int) -> None:
        """Say which number was meant."""
        super().__init__(f"#{number} isn't an open epic that somebody here agreed to.")


def pick(client: Client, repo: str, epic: int | None = None) -> dict[str, Any]:
    """Return the next issue, and why each one before it was passed over.

    Titles stay out of the answer, because they're words from outside.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        epic: Look only at the issues in this epic, and in the ones inside it.

    Raises:
        NotAnEpicError: There's no such epic.
        HelperError: GitHub failed, or part of a list is missing.
    """
    if read_pause(client, repo):
        return _answer(PAUSED)
    issues = list_issues(client, repo)
    backlog = Backlog(client, repo, [each for each in issues if is_work(each)])
    skipped: list[dict[str, Any]] = []
    more = {"skipped": skipped, "not_agreed": _find_not_agreed(issues)}
    for parent, number in _walk(backlog, epic):
        why = backlog.why_not(number)
        if not why:
            found = {"next": number, "url": backlog.issues[number]["html_url"]}
            return _answer(READY, **found, epic=parent, **more)
        skipped.append({"issue": number, "why": why})
    return _answer(ALL_WAIT if skipped else ALL_DONE, **more)


def _walk(backlog: Backlog, epic: int | None) -> Iterator[tuple[int | None, int]]:
    """Go through every open issue in order, or only the ones in one epic."""
    if epic is None:
        return backlog.in_order()
    if epic not in backlog.issues or not backlog.is_epic(epic):
        raise NotAnEpicError(epic)
    return backlog.under(epic)


def _find_not_agreed(issues: list[Any]) -> list[int]:
    """Return the open issues that nobody here agreed to, like a stranger's."""
    is_open = (each for each in issues if each["state"] == "open")
    return [
        each["number"]
        for each in is_open
        if not (is_work(each) or is_pause_issue(each))
    ]


def _answer(why: str, **found: Any) -> dict[str, Any]:
    """Fill in the parts that weren't found."""
    empty: dict[str, Any] = {
        "next": None,
        "url": None,
        "epic": None,
        "skipped": [],
        "not_agreed": [],
    }
    return empty | found | {"why": why}
