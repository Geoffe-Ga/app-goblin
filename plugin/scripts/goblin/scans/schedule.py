"""Remember how often the person wants fixes, and say when one may start.

The answer is a file in the app's repo, so every later chat finds it and none has to
ask again. It's a preference and never an approval: anyone who can change the repo can
change the file, and all that does is make a fix come sooner or later. Nothing gets
built without a yes.
"""

import json
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.state.look import PLANNING_FOLDER

FILE = f"{PLANNING_FOLDER}/fixes.json"
DAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
RHYTHMS = {1: "every {}", 2: "every other {}", 4: "every fourth {}"}
SERIOUS = frozenset({"critical", "high"})
POINTER = "chat:"
QUESTION = """\
Scans file what they find, and nothing gets built before a yes. How often do you want \
to look at the fixes? I ask this once.

**My pick:** Serious holes right away, and everything else every other Tuesday.
**Why:** A serious hole can hurt people today. The rest can wait a few days, so you \
get one short list and not a question every day.
**The best case against it:** A small bug can annoy people for two weeks before \
anyone looks at it.
**What would change my mind:** People pay for the app or use it for work every day. \
Then every Tuesday is better.
"""


class ScheduleError(Exception):
    """There's no answer to go by, and the message says why."""


@dataclass(frozen=True)
class Schedule:
    """When fixes may start."""

    # A day that fixes start on. Its weekday counts for all the others.
    first: date
    weeks: int = 2
    serious_at_once: bool = True

    @property
    def text(self) -> str:
        """Say it the way the person would."""
        rest = RHYTHMS[self.weeks].format(DAYS[self.first.weekday()])
        if self.serious_at_once:
            return f"Serious holes right away, and everything else {rest}."
        return f"Everything {rest}, serious holes too."

    def next_day(self, today: date) -> date:
        """Return today when fixes start today, or the next day that they do."""
        every = timedelta(weeks=self.weeks)
        return today + (self.first - today) % every

    def due(self, severity: str, today: date, *, hole: bool) -> date:
        """Return the day when a fix for something this bad may start."""
        if hole and self.serious_at_once and severity in SERIOUS:
            return today
        return self.next_day(today)


# A Tuesday. Until the person answers, their fixes keep to this.
DEFAULT = Schedule(first=date(2026, 12, 29))


def starting(day: str, today: date) -> date:
    """Return the first day with this name, today included."""
    return today + timedelta(days=(DAYS.index(day) - today.weekday()) % len(DAYS))


def read_schedule(app: Path) -> Schedule | None:
    """Return the person's answer, or None when nobody has asked them yet.

    Raises:
        ScheduleError: The file is damaged.
        OSError: The file can't be read.
    """
    path = app / FILE
    if not path.exists():
        return None
    try:
        return _read(json.loads(path.read_bytes()))
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        raise ScheduleError(
            f"{FILE} is damaged. Put back its last good version from git, or delete it "
            "and ask again."
        ) from error


def _read(saved: dict[str, Any]) -> Schedule:
    """Read each part as the kind it has to be."""
    schedule = Schedule(
        first=date.fromisoformat(saved["first"]),
        weeks=saved["weeks"],
        serious_at_once=saved["serious_at_once"],
    )
    # To Python, true and 2.0 are numbers of weeks as well.
    kinds = type(schedule.weeks), type(schedule.serious_at_once)
    if kinds != (int, bool) or schedule.weeks not in RHYTHMS:
        raise ValueError(FILE)
    return schedule


def save_schedule(app: Path, schedule: Schedule, message: str, source: Source) -> None:
    """Write the answer down, with a pointer to the message that gave it.

    Raises:
        ScheduleError: The answer isn't the person's own, or there's no plan here.
        OSError: The file can't be written.
    """
    try:
        yes = Yes(message, source)
    except ApprovalError as error:
        raise ScheduleError(error) from error
    path = app / FILE
    if not path.parent.is_dir():
        raise ScheduleError(f"There's no {PLANNING_FOLDER} in {app}.")
    saved = asdict(schedule) | {
        "first": schedule.first.isoformat(),
        "message": f"{POINTER}{yes.message}",
    }
    path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
