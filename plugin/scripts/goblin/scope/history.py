"""Keep what each finished epic took, so the next plan can say what to expect.

Only numbers are kept, and no word from the app. They're in the person's private repo,
beside the list of their apps, because the next forecast is often for another app.
"""

import json
import math
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any

from goblin.github.client import Client, HelperError, pick
from goblin.github.issues import is_trusted
from goblin.github.pages import read_all
from goblin.github.subissues import read_epic
from goblin.lane.rules import closes
from goblin.review.trust import REVIEW_APP
from goblin.review.verdict import NotAVerdictError, read_verdict
from goblin.state.github_state import is_work
from goblin.status.files import read_file, save_file
from goblin.status.registry import find_home, open_home, open_or_make_home

HISTORY_FILE = "epics.jsonl"
A_DAY = timedelta(days=1)


class NotFinishedError(HelperError):
    """The epic can't say what it took, because it isn't done."""


class DamagedHistoryError(HelperError):
    """The file doesn't hold what it should, so nothing is read or saved."""

    def __init__(self, home: str, line: int) -> None:
        """Say where, and what can be done about it."""
        super().__init__(
            f"Line {line} of {HISTORY_FILE} in {home} is damaged. Bring back an "
            "earlier version from its history on GitHub, or take that line out."
        )


@dataclass(frozen=True)
class Took:
    """What one epic took, from its first pull request to its last merge.

    The repo is GitHub's number for it, which stays when somebody renames the app.
    """

    repo: int
    epic: int
    # Its issues that a pull request built.
    size: int
    days: float
    # How often the checks ran on a pull request, and how often it was reviewed.
    checks: int
    reviews: int


def record(client: Client, repo: str, epic: int) -> dict[str, Any]:
    """Save what a finished epic took, once.

    Raises:
        NotFinishedError: It has no issues, one is still open, or none was built.
        DamagedHistoryError: What was saved before can't be read.
        HelperError: GitHub failed, or the private repo can't be used.
    """
    took = measure(client, repo, epic)
    home = find_home(client)
    open_or_make_home(client, home)
    held, version = _read(client, home)
    lines = {(each.repo, each.epic): each for each in parse(held, home)}
    if before := lines.get((took.repo, took.epic)):
        return asdict(before) | {"list": home, "added": False}
    start = held if held.endswith("\n") or not held else f"{held}\n"
    text = f"{start}{json.dumps(asdict(took))}\n"
    why = "Add what an epic took"
    save_file(client, home, HISTORY_FILE, text.encode(), version, why)
    return asdict(took) | {"list": home, "added": True}


def read_history(client: Client) -> tuple[Took, ...]:
    """Return what every finished epic took, the oldest first.

    Raises:
        ListOutOfReachError: There's no private repo yet, or no access to it.
        DamagedHistoryError: What was saved can't be read.
        HelperError: GitHub failed, or the repo isn't private.
    """
    home = find_home(client)
    open_home(client, home)
    return tuple(parse(_read(client, home)[0], home))


def measure(client: Client, repo: str, epic: int) -> Took:
    """Count what an epic took, from what GitHub kept.

    Raises:
        NotFinishedError: It has no issues, one is still open, or none was built.
        HelperError: GitHub failed, or part of a list is missing.
    """
    issues = read_finished(client, repo, epic)
    pulls = find_merged(client, repo, epic, issues)
    return Took(
        repo=int(pick(client.request("GET", f"/repos/{repo}"), "id")["id"]),
        epic=epic,
        size=count_built(repo, issues, pulls),
        days=count_days(pulls),
        checks=sum(count_checks(client, repo, pull) for pull in pulls),
        reviews=sum(count_reviews(client, repo, pull) for pull in pulls),
    )


def read_finished(client: Client, repo: str, epic: int) -> set[int]:
    """Return the epic's issues, when every one of them is closed.

    Raises:
        NotFinishedError: It has no issues, or one is still open.
        HelperError: GitHub failed, or part of a list is missing.
    """
    work = [each for each in read_epic(client, repo, epic).children if is_work(each)]
    if not work:
        raise NotFinishedError(f"#{epic} has no issues linked to it on GitHub.")
    if still_open := [each["number"] for each in work if each["state"] == "open"]:
        named = ", ".join(f"#{number}" for number in still_open)
        raise NotFinishedError(f"Epic #{epic} isn't finished. Still open: {named}.")
    return {int(each["number"]) for each in work}


def count_built(repo: str, issues: set[int], pulls: list[Any]) -> int:
    """Count the issues that a pull request built. One can close without any work."""
    return len(issues & set().union(*(closes(pull, repo) for pull in pulls)))


def count_days(pulls: list[Any]) -> float:
    """Return the days from the first pull request to the last merge.

    It's rounded up to a minute or two, so nothing takes no time.
    """
    start = min(datetime.fromisoformat(pull["created_at"]) for pull in pulls)
    end = max(datetime.fromisoformat(pull["merged_at"]) for pull in pulls)
    return max(1, math.ceil((end - start) * 1000 / A_DAY)) / 1000


def parse(held: str, home: str) -> Iterator[Took]:
    """Read one epic from each line.

    Raises:
        DamagedHistoryError: A line isn't about an epic.
    """
    for number, line in enumerate(held.splitlines(), 1):
        try:
            took = Took(**json.loads(line))
        except (TypeError, ValueError, RecursionError) as error:
            raise DamagedHistoryError(home, number) from error
        if not _is_sound(took):
            raise DamagedHistoryError(home, number)
        yield took


def _is_sound(took: Took) -> bool:
    """Say whether every part is a number that an epic can have."""
    parts = asdict(took)
    days = parts.pop("days")
    # To Python, true is a number.
    if any(isinstance(part, bool) for part in (days, *parts.values())):
        return False
    has_days = isinstance(days, int | float) and math.isfinite(days) and days > 0
    are_whole = all(isinstance(part, int) and part >= 0 for part in parts.values())
    return has_days and are_whole and took.size > 0


def _read(client: Client, home: str) -> tuple[str, str | None]:
    """Return the file's text, and the version that a change has to name."""
    held, version = read_file(client, home, HISTORY_FILE) or (b"", None)
    return held.decode("utf-8", errors="replace"), version


def find_merged(client: Client, repo: str, epic: int, issues: set[int]) -> list[Any]:
    """Return each merged pull request that closes one of an epic's issues.

    Raises:
        NotFinishedError: There's none, so nothing was built.
        HelperError: GitHub failed, or part of a list is missing.
    """
    # All of them, because an open one that closes meanwhile would move the others.
    path = f"/repos/{repo}/pulls"
    found = [
        pull
        for pull in read_all(client, path, state="all", sort="created", direction="asc")
        if pull["merged_at"] and is_trusted(pull) and closes(pull, repo) & issues
    ]
    if not found:
        raise NotFinishedError(
            f"No merged pull request closes an issue of epic #{epic}, so there's "
            "nothing to learn from it."
        )
    return found


def count_checks(client: Client, repo: str, pull: Any) -> int:
    """Count how often the checks ran on a pull request."""
    branch = pull["head"]["ref"]
    asked = {"branch": branch, "event": "pull_request"}
    path = f"/repos/{repo}/actions/runs"
    # GitHub drops a filter it can't read, and an older pull request can have had a
    # branch with the same name.
    return sum(
        run["head_branch"] == branch
        and pull["created_at"] <= run["created_at"] <= pull["merged_at"]
        for run in read_all(client, path, inside="workflow_runs", **asked)
    )


def count_reviews(client: Client, repo: str, pull: Any) -> int:
    """Count the verdicts that the reviewer gave on a pull request."""
    path = f"/repos/{repo}/issues/{pull['number']}/comments"
    return sum(map(_is_verdict, read_all(client, path)))


def _is_verdict(comment: Any) -> bool:
    """Say whether a comment is the reviewer's verdict."""
    if (comment["user"] or {}).get("login") != REVIEW_APP:
        return False
    try:
        read_verdict(comment["body"] or "")
    except NotAVerdictError:
        return False
    return True
