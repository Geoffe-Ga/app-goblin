"""Turn what's stored into the card and the page."""

from collections import Counter
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from drain_board.reports import HOUR
from drain_board.store import Repo

LINK = "https://geoffe-gallinger.com/workshop/app-goblin/dashboard/"
BLOCK_HOURS = 4
# Seven days of 4-hour blocks.
CARD_BLOCKS = 42
CARD_REPOS = 3
DAY = 24


def zone_of(name: str) -> tzinfo:
    """Find a time zone by name. One that nobody knows counts as UTC."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return UTC


def moment(seconds: int | None) -> str | None:
    """Write a moment for the page, which turns it into the person's own time."""
    if seconds is None:
        return None
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def block_ends(now: datetime, zone: tzinfo, count: int) -> list[int]:
    """List when the last `count` blocks end, in hours since 1970, oldest first.

    Blocks start at midnight, 4, 8, noon, 4 and 8 on the person's own clock, so they
    stay put when the clocks change.
    """
    here = now.astimezone(zone).replace(tzinfo=None)
    start = here.replace(
        hour=here.hour - here.hour % BLOCK_HOURS, minute=0, second=0, microsecond=0
    )
    walls = [start + timedelta(hours=BLOCK_HOURS * (1 - i)) for i in range(count)]
    return [int(w.replace(tzinfo=zone).timestamp()) // HOUR for w in reversed(walls)]


def open_at(repo: Repo, ends: list[int]) -> list[int]:
    """Work back from today's count to how many were open when each block ended."""
    counts = []
    still_open = repo.open or 0
    rows = list(repo.hours)
    for end in reversed(ends):
        while rows and rows[-1][0] >= end:
            _, filed, closed = rows.pop()
            still_open += closed - filed
        counts.append(max(0, still_open))
    return counts[::-1]


def worked(repo: Repo, since: int) -> int:
    """Count the issues that were filed or closed from this hour on."""
    return sum(filed + closed for hour, filed, closed in repo.hours if hour >= since)


def closed_since(repo: Repo, since: int) -> int:
    """Count the issues that were closed from this hour on."""
    return sum(closed for hour, _, closed in repo.hours if hour >= since)


def short_names(repos: list[Repo]) -> dict[str, str]:
    """Leave out the owner, unless two repos would then look the same."""
    seen = Counter(repo.repo.split("/")[1].lower() for repo in repos)
    return {
        r.repo: (
            r.repo.split("/")[1] if seen[r.repo.split("/")[1].lower()] == 1 else r.repo
        )
        for r in repos
    }


def card(repos: list[Repo], now: datetime, zone: tzinfo) -> dict[str, Any]:
    """Pick the three repos where most is happening, with a week of each."""
    hour = int(now.timestamp()) // HOUR
    counted = [repo for repo in repos if repo.open is not None]
    busiest = sorted(
        counted,
        key=lambda r: (
            -worked(r, hour - DAY + 1),
            -worked(r, hour - 7 * DAY + 1),
            -(r.open or 0),
            r.repo.lower(),
        ),
    )[:CARD_REPOS]
    names = short_names(repos)
    ends = block_ends(now, zone, CARD_BLOCKS)
    return {
        "version": 1,
        "goblin": "app",
        "kind": "card",
        "listed": len(repos),
        "waiting": sum(len(repo.questions) for repo in repos),
        "repos": [
            {
                "name": names[repo.repo],
                "open": repo.open,
                "closed": closed_since(repo, hour - DAY + 1),
                "asks": len(repo.questions),
                "blocks": open_at(repo, ends),
            }
            for repo in busiest
        ],
        "link": LINK,
    }


def summary(view: dict[str, Any]) -> str:
    """Say what the card shows, for a chat that can't draw it."""
    if not view["listed"]:
        return f"No repos are on the list yet. The person adds them at {LINK}"
    if not view["repos"]:
        return f"The repos were just added, so nothing is counted yet. {LINK}"
    parts = ", ".join(
        f"{repo['name']} {repo['open']} open ({repo['closed']} closed in 24 hours)"
        for repo in view["repos"]
    )
    waiting = view["waiting"]
    asks = {0: "Nothing waits on the person", 1: "1 question waits on the person"}
    said = asks.get(waiting, f"{waiting} questions wait on the person")
    return f"{parts}. {said}. {LINK}"


def page(repos: list[Repo]) -> dict[str, Any]:
    """Give the page everything, by the hour. It makes the blocks on its own clock."""
    names = short_names(repos)
    return {
        "version": 1,
        "goblin": "app",
        "kind": "page",
        "repos": [
            {
                "repo": repo.repo,
                "name": names[repo.repo],
                "open": repo.open,
                "checked": moment(repo.checked),
                "hours": [list(row) for row in repo.hours],
                "questions": [
                    {"text": q.text, "app": q.app, "web": q.web} for q in repo.questions
                ],
            }
            for repo in repos
        ],
    }
