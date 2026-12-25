"""Keep the day the review token was made, and warn before its year is up.

GitHub never shows a secret, so the token itself can't say how old it is. The day
is written into the app's repo when it's saved. The token never is.
"""

import json
from collections.abc import Callable
from datetime import date, timedelta
from http import HTTPStatus
from pathlib import Path

from goblin.github.client import Client, GitHubError
from goblin.github.repo import NO_ACCESS
from goblin.setup.choices import SetupError
from goblin.state.look import PLANNING_FOLDER, bytes_on_github

FILE = "token.json"
MADE = "made"
LASTS = timedelta(days=365)
WARN_BEFORE = timedelta(days=30)

RENEW = "Make a new one with the connect-reviewer skill."
RUNS_OUT = "The review token runs out on {day}, in {left}. " + RENEW
RAN_OUT = (
    "The review token ran out on {day}, so no review can run and nothing merges by "
    "itself. " + RENEW
)
UNKNOWN = (
    "Nobody knows when the review token runs out, because the day it was made isn't "
    "written down. The connect-reviewer skill says how to add it."
)


def save_made(app: Path, made: date, today: date) -> Path:
    """Write down the day a token was made, in a clone of the app's repo.

    Raises:
        SetupError: The day can't be right, or this isn't a clone.
        OSError: The file can't be written.
    """
    if not today - LASTS < made <= today:
        raise SetupError(
            f"{made} can't be right. A working token was made in the last year."
        )
    if not (app / ".git").exists():
        raise SetupError(f"{app} isn't a clone of a repo.")
    page = app / PLANNING_FOLDER / FILE
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(json.dumps({MADE: made.isoformat()}) + "\n", encoding="utf-8")
    return page


def warn(made: date | None, today: date) -> str | None:
    """Say when the token runs out if that's soon, or that nobody knows."""
    if made is None or made > today:
        return UNKNOWN
    day = made + LASTS
    if day <= today:
        return RAN_OUT.format(day=day)
    if day - today > WARN_BEFORE:
        return None
    left = (day - today).days
    return RUNS_OUT.format(day=day, left="1 day" if left == 1 else f"{left} days")


def look_at_token(
    client: Client, repo: str, today: date, is_connected: Callable[[], bool]
) -> str | None:
    """Return what to tell the person about the token's age, if anything.

    Args:
        client: Sends the requests.
        repo: The app's repo, as owner/name.
        today: The day to count from.
        is_connected: Says whether the reviewer works. It's asked only when no day
            is written down, because without a reviewer there's no token either.

    Raises:
        GitHubError: GitHub failed.
    """
    made = _read_made(client, repo)
    if made is None and not _has_token(is_connected):
        return None
    return warn(made, today)


def _has_token(is_connected: Callable[[], bool]) -> bool:
    """Ask about the reviewer. A key that may not look has nothing to report."""
    try:
        return is_connected()
    except GitHubError as error:
        if error.status in NO_ACCESS:
            return False
        raise


def _read_made(client: Client, repo: str) -> date | None:
    """Return the day that's written in the repo, or None if there's no such day."""
    address = f"/repos/{repo}/contents/{PLANNING_FOLDER}/{FILE}"
    try:
        return date.fromisoformat(json.loads(bytes_on_github(client, address))[MADE])
    except GitHubError as error:
        # An answer that can't be read is as good as no answer.
        if error.status in {HTTPStatus.NOT_FOUND, HTTPStatus.OK}:
            return None
        raise
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
