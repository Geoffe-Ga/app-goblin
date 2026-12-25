"""Say what a test with real people shows, and what it doesn't.

A few people are never enough to pick a winner, and an early lead is mostly luck.
So until the number that was settled before the start is reached, this names no
leader, not even as a hint. After that it says how big the difference could be,
and a test that ends without a clear one is an answer too.
"""

import math
import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, timedelta
from typing import NamedTuple

from goblin.design.ab import ALARM, Trial, TrialError

# The app writes this as a line of its own. A host may put the time in front, or wrap
# it in JSON. The same words in the middle of something else aren't the app's.
LINE = re.compile(
    r"(?:^(?:[\dTZ:.,+-]+[ \t]+){0,2}|\":[ \t]*\")"
    r"side-by-side (?P<name>[a-z][a-z0-9-]*) (?P<start>[0-9a-f]{8})"
    r" saw-a=(\d{1,9}) did-a=(\d{1,9}) saw-b=(\d{1,9}) did-b=(\d{1,9})"
    r"(?=[ \t\r]*$|(?:\\n)?\")",
    re.MULTILINE,
)
NAMES = ("saw-a", "did-a", "saw-b", "did-b")
# Weekends bring other people than Mondays do.
SHORTEST = timedelta(days=7)
# Half of the people should get each version. Luck alone gets further from that than
# this about once in a thousand tests.
UNEVEN = 3.29

NOTHING_COUNTED = (
    "The log holds no numbers for {}. Is the test live, and the log its own?"
)
IMPOSSIBLE = "The log says that more people did it than saw the page. Look at the app."
NOT_STARTED = "The test hasn't started, so there's nothing to read."
SO_FAR = "{:,} people so far: {:,} got today's version and {:,} got the new one."
CANT_TELL = "Can't tell yet."
NEEDS = (
    "It needs {:,} for each, as settled before the start. I'm not saying which one is "
    "ahead, because a lead this early is mostly luck."
)
TOO_SHORT = "It has to run for a whole week, because weekends bring other people."
STOPPED = (
    "It was stopped before enough people saw it, so it can't settle this. Choose by "
    "eye, or run it again."
)
UNEVEN_SPLIT = (
    "Don't go by this test. Half of the people should have got each version, and luck "
    "alone almost never gets this far from half. Something in the app counts or shows "
    "one of the two wrong. Find that first."
)
SHARES = (
    "Of 100 people, {:.1f} did it with today's version and {:.1f} with the new one "
    "({:,} of {:,}, and {:,} of {:,})."
)
WINNER = "{} did better."
RANGE = (
    "The real difference is probably between {:.1f} and {:.1f} more people in 100. "
    "Where in there, nobody can say."
)
NO_WINNER = "No clear difference."
NO_WINNER_RANGE = (
    "The new version could be anywhere from {:.1f} worse to {:.1f} better in 100. A "
    "difference bigger than that is unlikely, and a smaller one can't be ruled out. "
    "Keep the one you like best."
)
LUCK = "About 1 in 20 tests of two pages that do equally well ends like this by luck."
STOP_NOW = "Stop the test now. Running it on until one side wins would only find luck."
LIMITS = (
    "What it doesn't show:",
    "- why people did it, or whether they liked the page",
    "- whether it lasts once people are used to it",
    "- anything about another page, or another change",
    "- people whose browsers ask not to be tracked, because they weren't counted",
    "Someone who used two devices counts as two people.",
)


class Totals(NamedTuple):
    """How many people saw each version, and how many of them did it."""

    saw_a: int
    did_a: int
    saw_b: int
    did_b: int


def add_log(trial: Trial, text: str) -> Trial:
    """Add what the app's log says to what was counted before.

    Each start of the server keeps totals of its own, and they only go up. So the
    same log can be read twice, or in pieces, and nobody is counted twice.

    Raises:
        TrialError: The log holds nothing about this test, or it can't be true.
    """
    runs = {start: counts.copy() for start, counts in trial.runs.items()}
    lines = [line for line in LINE.finditer(text) if line["name"] == trial.plan.name]
    if not lines:
        raise TrialError(NOTHING_COUNTED.format(trial.plan.name))
    for line in lines:
        held = runs.setdefault(line["start"], dict.fromkeys(NAMES, 0))
        for name, number in zip(NAMES, line.groups()[2:], strict=True):
            held[name] = max(held[name], int(number))
    added = replace(trial, runs=runs)
    add_up(added)
    return added


def add_up(trial: Trial) -> Totals:
    """Return the totals over every start of the server.

    Raises:
        TrialError: The numbers can't be true.
    """
    totals = Totals(
        *(sum(counts[name] for counts in trial.runs.values()) for name in NAMES)
    )
    if totals.did_a > totals.saw_a or totals.did_b > totals.saw_b:
        raise TrialError(IMPOSSIBLE)
    return totals


def read_result(trial: Trial, day: date) -> list[str]:
    """Say what the test shows on this day, in words for the person.

    Raises:
        TrialError: It hasn't started, or its numbers can't be true.
    """
    if not trial.started:
        raise TrialError(NOT_STARTED)
    totals = add_up(trial)
    ended = date.fromisoformat(trial.stopped) if trial.stopped else day
    is_short = ended - date.fromisoformat(trial.started) < SHORTEST
    if is_short or min(totals.saw_a, totals.saw_b) < trial.plan.needed:
        return [*_explain_wait(trial, totals, is_short=is_short)]
    if _is_uneven(totals):
        return [UNEVEN_SPLIT]
    lines = _explain_difference(totals)
    return [*lines, *([] if trial.stopped else [STOP_NOW]), "", *LIMITS]


def find_range(totals: Totals) -> tuple[float, float]:
    """Return how much better the new version could really be, from low to high.

    This is Newcombe's way to compare two shares, from Wilson's range for each. It
    holds up when only a few people did it.
    """
    old, new = totals.did_a / totals.saw_a, totals.did_b / totals.saw_b
    old_low, old_high = _find_share(totals.did_a, totals.saw_a)
    new_low, new_high = _find_share(totals.did_b, totals.saw_b)
    apart = new - old
    return (
        apart - math.hypot(new - new_low, old_high - old),
        apart + math.hypot(new_high - new, old - old_low),
    )


def _find_share(did: int, saw: int) -> tuple[float, float]:
    """Return how small and how big a share could really be."""
    square = ALARM**2
    middle = (did + square / 2) / (saw + square)
    around = math.sqrt(did * (saw - did) / saw + square / 4)
    around *= ALARM / (saw + square)
    return middle - around, middle + around


def _is_uneven(totals: Totals) -> bool:
    """Say whether one version was shown too often for a fair split."""
    both = totals.saw_a + totals.saw_b
    return abs(totals.saw_a - totals.saw_b) > UNEVEN * math.sqrt(both)


def _explain_wait(trial: Trial, totals: Totals, *, is_short: bool) -> Iterator[str]:
    """Say why there's no answer, and never who's ahead."""
    seen = SO_FAR.format(totals.saw_a + totals.saw_b, totals.saw_a, totals.saw_b)
    if trial.stopped:
        yield from ("Can't tell.", seen, STOPPED)
        return
    yield from (CANT_TELL, seen, NEEDS.format(trial.plan.needed))
    if is_short:
        yield TOO_SHORT


def _explain_difference(totals: Totals) -> Iterator[str]:
    """Say which version did better, or that nobody can tell them apart."""
    low, high = (share * 100 for share in find_range(totals))
    shares = SHARES.format(
        *(100 * totals.did_a / totals.saw_a, 100 * totals.did_b / totals.saw_b),
        *(totals.did_a, totals.saw_a, totals.did_b, totals.saw_b),
    )
    if low <= 0 <= high:
        yield from (NO_WINNER, shares, NO_WINNER_RANGE.format(-low, high))
    elif low > 0:
        far = RANGE.format(low, high)
        yield from (WINNER.format("The new version"), shares, far, LUCK)
    else:
        far = RANGE.format(-high, -low)
        yield from (WINNER.format("Today's version"), shares, far, LUCK)
