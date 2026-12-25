"""Say what a finished epic used, and name what nobody can know.

A number that couldn't be read is never filled in with a guess. How much of a Claude
plan went into the epic is always such a number.
"""

from collections.abc import Callable
from typing import Any

from goblin.github.client import Client, HelperError
from goblin.scope.history import (
    count_built,
    count_checks,
    count_days,
    count_reviews,
    find_merged,
    read_finished,
)

HOURS = 24
UNKNOWN = "unknown"
CLAUDE = (
    "How much of the Claude plan it used isn't known, because App Goblin can't read "
    "that. The person can see it in Claude, under Settings, then Usage."
)
UNREAD = "GitHub didn't give {}, so there may be more than this counts."


def sum_up(client: Client, repo: str, epic: int) -> dict[str, Any]:
    """Return what an epic used, in numbers and in words for the person.

    Args:
        client: Asks GitHub.
        repo: The repo as owner/name.
        epic: A finished epic.

    Raises:
        NotFinishedError: One of its issues is still open, or none was built.
        HelperError: GitHub failed before anything could be counted.
    """
    issues = read_finished(client, repo, epic)
    pulls = find_merged(client, repo, epic, issues)
    checks, no_checks = _add_up(count_checks, client, repo, pulls)
    reviews, no_reviews = _add_up(count_reviews, client, repo, pulls)
    unread = [
        f"the {kind} of {', '.join(f'#{number}' for number in missing)}"
        for kind, missing in (("checks", no_checks), ("reviews", no_reviews))
        if missing
    ]
    built, days = count_built(repo, issues, pulls), count_days(pulls)
    took = (
        f"Epic #{epic} took {_count(built, 'issue')} and {_say_time(days)}, from its "
        f"first pull request to its last merge. The checks ran {_say_times(checks)}, "
        f"and Claude reviewed {_say_times(reviews)}."
    )
    missed = [UNREAD.format(" and ".join(unread))] if unread else []
    return {
        "issues": built,
        "days": days,
        "checks": checks,
        "reviews": reviews,
        "claude_usage": UNKNOWN,
        "unread": unread,
        "text": " ".join([took, *missed, CLAUDE]),
    }


def _add_up(
    count: Callable[[Client, str, Any], int],
    client: Client,
    repo: str,
    pulls: list[Any],
) -> tuple[int, list[int]]:
    """Return the sum over the pull requests, and the ones that couldn't be read."""
    total, missing = 0, []
    for pull in pulls:
        try:
            total += count(client, repo, pull)
        except HelperError:
            missing.append(int(pull["number"]))
    return total, missing


def _count(number: int, what: str) -> str:
    """Write a number of things."""
    return f"{number} {what}{'' if number == 1 else 's'}"


def _say_times(number: int) -> str:
    """Say how often something happened."""
    return "once" if number == 1 else _count(number, "time")


def _say_time(days: float) -> str:
    """Say how long something took, in the unit that a person would pick."""
    if (hours := round(days * HOURS)) < 1:
        return "less than an hour"
    if hours < HOURS:
        return _count(hours, "hour")
    rounded = round(days, 1)
    return f"{rounded:g} day{'' if rounded == 1 else 's'}"
