"""Follow one deploy until it's settled, and say what to do about it.

Railway keeps the old version up until the new one passes its health check. So a
new version that never answers leaves the old one in place. One that breaks right
after it went live has to be taken back.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from goblin.deploy.shared import HEALTH, MARK
from goblin.deploy.site import Ask

SECONDS_BETWEEN = 10
# Shorter than for the first look, so that a silent app is called out soon.
SECONDS_TO_ANSWER = 10
# One good or bad answer can be luck. This many in a row can't.
GOOD_IN_A_ROW = 3
BAD_IN_A_ROW = 6


class Outcome(Enum):
    """How a deploy ended."""

    LIVE = "live"
    BROKEN = "broken"
    NEVER_CAME = "never came"
    SILENT = "silent"


@dataclass(frozen=True)
class Look:
    """What the live app said at one moment."""

    version: str
    problem: str | None
    is_test: bool = False


@dataclass(frozen=True)
class Report:
    """How a deploy ended, and the last thing the app said."""

    outcome: Outcome
    last: Look


@dataclass(frozen=True)
class Clock:
    """Tells the time in seconds, and waits. A test brings its own."""

    now: Callable[[], float] = time.monotonic
    wait: Callable[[float], None] = time.sleep


@dataclass
class _Tally:
    """Counts looks in a row, until they settle how the deploy went."""

    commit: str
    going_back: bool = False
    good: int = 0
    bad: int = 0
    was_up: bool = False

    def settle(self, latest: Look) -> Outcome | None:
        """Count one more look, and return the outcome once it's certain."""
        # A version from before the header existed says nothing about itself.
        unnamed = self.going_back and not latest.version
        is_new = unnamed or latest.version == self.commit
        if latest.problem is None:
            self.was_up, self.bad = True, 0
            self.good = self.good + 1 if is_new else 0
            return Outcome.LIVE if self.good == GOOD_IN_A_ROW else None
        self.good = 0
        # An app that was down all along may be waiting for this very version.
        self.bad += is_new or self.was_up
        return Outcome.BROKEN if self.bad == BAD_IN_A_ROW else None


def look(ask: Ask) -> Look:
    """Ask for the health and for the front page, as a visitor would get it."""
    health = ask("GET", HEALTH)
    if not health.went_well:
        return Look(health.version, f"{HEALTH} {health}")
    front = ask("GET", "/")
    # While two versions take turns, it's neither of them.
    version = front.version if front.version == health.version else ""
    problem = None if front.is_up else f"the front page {front}"
    return Look(version, problem, is_test=MARK in front.text)


def follow(
    ask: Ask, commit: str, minutes: int, clock: Clock, *, going_back: bool = False
) -> Report:
    """Look at the live app until the deploy of a commit is settled.

    Args:
        ask: Asks the live app for a page.
        commit: The commit that should go live.
        minutes: How long to keep looking.
        clock: Tells the time between looks.
        going_back: Whether an older version was put back, which may not name itself.
    """
    tally = _Tally(commit, going_back)
    end = clock.now() + minutes * 60
    while True:
        latest = look(ask)
        if outcome := tally.settle(latest):
            return Report(outcome, latest)
        if clock.now() >= end:
            return Report(_run_out(latest), latest)
        clock.wait(SECONDS_BETWEEN)


def _run_out(latest: Look) -> Outcome:
    """Say how a deploy ended that nothing settled in time."""
    if latest.problem:
        return Outcome.BROKEN
    return Outcome.NEVER_CAME if latest.version else Outcome.SILENT


def explain(report: Report, commit: str, before: str) -> str:
    """Say what happened, and what the goblin does next."""
    new, old = commit[:7], before[:7]
    if report.outcome is Outcome.LIVE:
        stage = "a test version" if report.last.is_test else "open to real people"
        return f"{new} is live and healthy, and it's {stage}."
    if report.outcome is Outcome.SILENT:
        return (
            "The app is up and doesn't say which version it is. Run "
            '"deploy.py prepare" again, so that it does.'
        )
    if report.outcome is Outcome.NEVER_CAME:
        return (
            f"{new} didn't go live. {report.last.version[:7]} is still up and "
            "healthy, so people notice nothing. Read the deploy's log on Railway."
        )
    return (
        f"The live app is broken: {report.last.problem}. Go back to {old} on "
        f"Railway now, then run this again with --commit {before} --before {before}."
    )
