"""Read what GitHub knows about the work, and what the goblin wrote down.

GitHub outranks the goblin's own state file. That file holds only pointers and
approvals, so it can be out of date and never decides the step.
"""

import json
import re
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError
from goblin.github.issues import MARKER, TRUSTED, is_trusted, list_issues
from goblin.github.pages import find_first
from goblin.state.look import PLANNING_FOLDER, bytes_on_github
from goblin.state.steps import STEP_NAMES, Issues, Step

STATE_FILE = "state.json"
PAUSE_MARKER = "paused"
# On every issue that only cleans up a rescued app, and on the epic around them.
CLEAN_UP = "clean-up"
# On every epic, whether a script filed it or somebody did it by hand.
EPIC = "epic"
DROPPED = frozenset({"not_planned", "duplicate"})
# The line that create_issue in the GitHub helper puts in an issue.
MARKED = re.compile(r"^<!-- goblin:[A-Za-z0-9.-]+ -->\r?$", re.MULTILINE)
UNREADABLE = (
    f"{STATE_FILE} can't be read, so no approval in it counts. The step comes from "
    "GitHub."
)


def read_work(client: Client, repo: str) -> list[Any]:
    """Return the issues that somebody here agreed to, in the order of their numbers.

    Raises:
        GitHubError: GitHub failed.
        IncompleteListError: Part of the list is missing.
    """
    return [issue for issue in list_issues(client, repo) if is_work(issue)]


def has_merged_pull(client: Client, repo: str) -> bool:
    """Say whether somebody here got a pull request merged.

    Raises:
        HelperError: GitHub failed, or part of the list is missing.
    """
    merged = find_first(
        client,
        f"/repos/{repo}/pulls",
        lambda pull: pull["merged_at"] and is_trusted(pull),
        state="closed",
    )
    return merged is not None


def is_pause_issue(issue: dict[str, Any]) -> bool:
    """Say whether an issue is the one that pauses the app, open or closed."""
    return MARKER.format(PAUSE_MARKER) in (issue.get("body") or "").splitlines()


def sum_up(work: list[Any]) -> Issues:
    """Say whether issues are missing, open or all closed."""
    if any(issue["state"] == "open" for issue in work):
        return "open"
    # A clean-up of a rescued app builds nothing. Its next epic is still to come.
    built = [issue for issue in work if not is_clean_up(issue)]
    return "closed" if built else "none"


def is_epic(issue: Any) -> bool:
    """Say whether an issue is an epic, which only a plan brings."""
    return any(label["name"] == EPIC for label in issue.get("labels") or ())


def is_clean_up(issue: Any) -> bool:
    """Say whether an issue only cleans up a rescued app."""
    return any(label["name"] == CLEAN_UP for label in issue.get("labels") or ())


def sum_up_clean_up(work: list[Any]) -> Issues:
    """Say how far the clean-up of a rescued app is."""
    states = {issue["state"] for issue in work if is_clean_up(issue)}
    return "open" if "open" in states else "closed" if states else "none"


def check_state_file(client: Client, repo: str, step: Step) -> str | None:
    """Return what to tell the person when the state file is damaged or behind.

    Raises:
        GitHubError: GitHub failed.
    """
    address = f"/repos/{repo}/contents/{PLANNING_FOLDER}/{STATE_FILE}"
    try:
        written = json.loads(bytes_on_github(client, address)).get("step", step.step)
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            return None
        if error.status == HTTPStatus.OK:
            return UNREADABLE
        raise
    except (ValueError, AttributeError, RecursionError):
        return UNREADABLE
    return None if written == step.step else _explain(written, step)


def _explain(written: Any, step: Step) -> str:
    """Say what the file claims. It can hold anybody's words, so only names pass."""
    if not any(written == name for name in STEP_NAMES):
        return UNREADABLE
    return f"{STATE_FILE} says {written}. GitHub shows {step.step}, and GitHub counts."


def is_work(issue: dict[str, Any]) -> bool:
    """Leave out dropped issues, a pause, and a stranger's, which nobody agreed to.

    A bot's issue needs the goblin's marker, because a bot also files findings that
    still wait for a yes.
    """
    by_a_member = issue.get("author_association") in TRUSTED
    marked = MARKED.search(issue.get("body") or "") is not None
    agreed = by_a_member or (is_trusted(issue) and marked)
    is_dropped = issue.get("state_reason") in DROPPED
    return agreed and not is_dropped and not is_pause_issue(issue)
