"""Say how long a size is likely to take, going by the epics that were finished.

It's always a range, because no two epics went at the same pace. With fewer than three
to go by there's no forecast at all.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from operator import attrgetter

from goblin.scope.history import Took
from goblin.scope.words import count

FEWEST = 3
HOURS = 24
MOMENT = "a few minutes"
NOTHING = "nothing to build"
TOO_FEW = (
    "There's too little to go on for a time. It takes {fewest} finished epics. So far: "
    "{found}."
)
BASIS = (
    "The times come from {epics} finished epics of {smallest} to {largest}. {held} of "
    "them fit this pace. An epic's time runs from its first pull request to its last "
    "merge, with nights and waiting in it. A plan is counted as if each piece is built "
    "after the one before."
)


@dataclass(frozen=True)
class Pace:
    """The days that one piece of work took, from the fast end to the slow one."""

    low: float
    high: float
    # What it rests on: how many epics, how many of them fit, and how big they were.
    epics: int
    held: int
    smallest: int
    largest: int

    def say_basis(self) -> str:
        """Say what the forecast rests on, and what it counts."""
        return BASIS.format(
            epics=self.epics,
            held=self.held if self.held < self.epics else "All",
            smallest=self.smallest,
            largest=count(self.largest),
        )


def find_pace(history: Sequence[Took]) -> Pace | None:
    """Return the closest range of paces that holds four in five of the epics.

    One that went far better or worse than the others then doesn't stretch it. Of two
    ranges as close as each other it's the slower one.
    """
    if len(history) < FEWEST:
        return None
    paces = sorted(took.days / took.size for took in history)
    held = math.ceil(len(paces) * 4 / 5)
    ranges = [
        (paces[start], paces[start + held - 1])
        for start in reversed(range(len(paces) - held + 1))
    ]
    # Twice as slow and twice as fast are the same distance, so divide.
    low, high = min(ranges, key=lambda ends: ends[1] / ends[0])
    sizes = sorted(map(attrgetter("size"), history))
    return Pace(low, high, len(paces), held, sizes[0], sizes[-1])


def say_too_few(found: int) -> str:
    """Say why there's no forecast."""
    return TOO_FEW.format(fewest=FEWEST, found=found or "none")


def say_time(pace: Pace, pieces: int) -> str:
    """Say how long this much work is likely to take, as a range.

    The fast end is rounded down and the slow one up, so rounding loses nothing.
    """
    if not pieces:
        return NOTHING
    low, unit = _round(pace.low * pieces, math.floor)
    high, high_unit = _round(pace.high * pieces, math.ceil)
    if (low, unit) == (high, high_unit):
        high += 1
    first = str(low) if unit == high_unit else _say(low, unit)
    return f"{first if low else MOMENT} to {_say(high, high_unit)}"


def _round(days: float, how: Callable[[float], int]) -> tuple[int, str]:
    """Return one end of a range in days, or in hours under a day."""
    number, unit = (days, "day") if days >= 1 else (days * HOURS, "hour")
    # A computer's 12 hours can be 12.000000000000002, which isn't 13.
    return how(round(number, 6)), unit


def _say(number: int, unit: str) -> str:
    """Write a number of hours or days."""
    return f"{number} {unit}{'' if number == 1 else 's'}"
