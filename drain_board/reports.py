"""Read what Duet sends, and refuse anything that isn't exactly the agreed shape.

An error message never repeats what was sent. It could hold the name of a repo that the
person never added, and that name must not end up in an answer or a log.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

HOUR = 3600
REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}")
APP_LINK = re.compile(r"aibo://(?:session|task)/[A-Za-z0-9_-]{1,100}")
WEB_LINK = re.compile(
    r"https://claude\.ai/(?:messages/chan_|code/session_)[A-Za-z0-9]{1,64}"
)
MAX_REPOS = 40
MAX_QUESTIONS = 10
MAX_TEXT = 200
MAX_COUNT = 100_000
# How far back the board remembers. The page shows two weeks.
KEEP_HOURS = 35 * 24


class BadReportError(ValueError):
    """Something in a request that the board can't take. The text is safe to show."""


@dataclass(frozen=True)
class Question:
    """One thing that waits for the person, and where in Duet to answer it."""

    text: str
    app: str
    web: str


@dataclass(frozen=True)
class RepoReport:
    """What Duet saw for one repo."""

    repo: str
    open: int
    start: int
    """The first hour that `hours` speaks for, in hours since 1970."""
    hours: tuple[tuple[int, int, int], ...]
    """(hour, filed, closed). An hour that's left out had neither."""
    questions: tuple[Question, ...] | None
    """None leaves the questions as they are."""


def need(ok: bool, problem: str) -> None:
    """Refuse the request with this problem unless `ok`."""
    if not ok:
        raise BadReportError(problem)


def read_repo(value: object) -> str:
    """Read an owner/name."""
    problem = "Write the repo as owner/name."
    if not isinstance(value, str) or not REPO.fullmatch(value.strip()):
        raise BadReportError(problem)
    name = value.strip()
    need(name.split("/")[1] not in (".", ".."), problem)
    return name


def read_count(value: object) -> int:
    """Read a number of issues."""
    problem = "A count is a whole number, 0 or more."
    # True and False are integers too, in Python.
    if not isinstance(value, int) or isinstance(value, bool):
        raise BadReportError(problem)
    need(0 <= value <= MAX_COUNT, problem)
    return value


def read_hour(value: object) -> int:
    """Read the start of an hour, such as 2026-01-02T15:00:00Z, as hours since 1970."""
    problem = "An hour looks like 2026-01-02T15:00:00Z."
    if not isinstance(value, str):
        raise BadReportError(problem)
    try:
        moment = datetime.strptime(value, "%Y-%m-%dT%H:00:00Z").replace(tzinfo=UTC)
    except ValueError:
        raise BadReportError(problem) from None
    return int(moment.timestamp()) // HOUR


def write_hour(hour: int) -> str:
    """Write hours since 1970 the way that read_hour reads them."""
    return datetime.fromtimestamp(hour * HOUR, UTC).strftime("%Y-%m-%dT%H:00:00Z")


def fields(value: object, wanted: set[str], optional: set[str]) -> Mapping[str, Any]:
    """Read an object that has these fields and no others."""
    if not isinstance(value, Mapping):
        problem = "Each entry is an object."
        raise BadReportError(problem)
    names = set(value)
    need(wanted <= names <= wanted | optional, "A field is missing or unknown.")
    return value


def items(value: object, most: int, what: str) -> Sequence[Any]:
    """Read a list that isn't too long."""
    if not isinstance(value, list) or len(value) > most:
        problem = f"{what} is a list of at most {most}."
        raise BadReportError(problem)
    return value


def read_question(value: object) -> Question:
    """Read one question, whose links can only lead into Duet."""
    entry = fields(value, {"text", "app", "web"}, set())
    text, app, web = entry["text"], entry["app"], entry["web"]
    if not all(isinstance(part, str) for part in (text, app, web)):
        problem = "A question's fields are words."
        raise BadReportError(problem)
    words = " ".join(text.split())
    need(0 < len(words) <= MAX_TEXT, f"A question has 1 to {MAX_TEXT} characters.")
    need(bool(APP_LINK.fullmatch(app)), "`app` opens a session or a task in Duet.")
    need(bool(WEB_LINK.fullmatch(web)), "`web` opens a chat or session on claude.ai.")
    return Question(words, app, web)


def read_hours(value: object, start: int, now: int) -> tuple[tuple[int, int, int], ...]:
    """Read rows of [hours after `start`, filed, closed], oldest first."""
    rows = []
    last = -1
    for row in items(value, KEEP_HOURS + 1, "`hours`"):
        if not isinstance(row, list) or len(row) != 3:
            problem = "Each hour is [hours after `from`, filed, closed]."
            raise BadReportError(problem)
        after, filed, closed = (read_count(part) for part in row)
        need(after > last, "The hours go from old to new, each once.")
        need(start + after <= now, "An hour hasn't started yet.")
        last = after
        rows.append((start + after, filed, closed))
    return tuple(rows)


def read_report(value: object, now: int) -> tuple[RepoReport, ...]:
    """Read a whole report. `now` is the current hour, in hours since 1970."""
    reports = []
    for item in items(value, MAX_REPOS, "`repos`"):
        entry = fields(item, {"repo", "open", "from", "hours"}, {"questions"})
        start = read_hour(entry["from"])
        need(
            now - KEEP_HOURS <= start <= now, "`from` is too far back or in the future."
        )
        asked = entry.get("questions")
        questions = (
            None
            if asked is None
            else tuple(map(read_question, items(asked, MAX_QUESTIONS, "`questions`")))
        )
        reports.append(
            RepoReport(
                repo=read_repo(entry["repo"]),
                open=read_count(entry["open"]),
                start=start,
                hours=read_hours(entry["hours"], start, now),
                questions=questions,
            )
        )
    names = [report.repo.lower() for report in reports]
    need(len(names) == len(set(names)), "Each repo comes once.")
    need(bool(names), "The report is empty.")
    return tuple(reports)
