"""Check a package before it's added: it's real, meant, settled and pinned.

Passing says nothing about what the package's code does. These checks stop the
common accidents: an invented name, a look-alike, and a version so new that
nobody has had time to notice what's wrong with it.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path

from goblin.safety.quote import quote
from goblin.safety.registries import (
    REGISTRIES,
    UNREADABLE,
    Fetch,
    NoAnswerError,
    NoSuchVersionError,
    Registry,
    Release,
)

# npm lets authors remove a new version for 72 hours, and most bad versions of
# known packages are found in about that time.
WAIT = timedelta(days=3)
# Names shorter than this are too close to each other to compare.
SHORTEST_COMPARED = 5


@dataclass(frozen=True)
class Wanted:
    """The package someone wants to add."""

    registry: str
    name: str
    version: str
    # The version in use now, when this one is said to be a security fix.
    replaces: str | None = None
    # The person said in chat that this exact name is the one they mean.
    name_confirmed: bool = False


@dataclass(frozen=True)
class Report:
    """The answer, and the words that explain it."""

    passed: bool
    text: str


@cache
def popular(registry: str) -> dict[str, str]:
    """Return well-known names, each under its form without dashes."""
    path = Path(__file__).parent / f"popular_{registry}.txt"
    _, *lines = path.read_text(encoding="utf-8").splitlines()
    return {squash(name): name for line in lines for name in line.split()}


def squash(name: str) -> str:
    """Drop what people forget when they type a name."""
    return re.sub(r"[-_.]", "", name.lower())


def edits_apart(first: str, second: str) -> int:
    """Count the letters added, dropped, changed or swapped between two words."""
    before: list[int] = []
    above = list(range(len(second) + 1))
    for row, letter in enumerate(first, 1):
        current = [row]
        for column, other in enumerate(second, 1):
            cost = min(
                above[column] + 1,
                current[column - 1] + 1,
                above[column - 1] + (letter != other),
            )
            swapped = other + second[column - 2 : column - 1]
            if row > 1 and first[row - 2 : row] == swapped:
                cost = min(cost, before[column - 2] + 1)
            current.append(cost)
        before, above = above, current
    return above[-1]


def looks_like(registry: str, name: str) -> str | None:
    """Return the well-known name that this one could be mistaken for."""
    known = popular(registry)
    short = squash(name)
    if match := known.get(short):
        # PyPI treats dashes, dots and underscores alike. npm doesn't.
        same = re.sub(r"[-_.]+", "-", name.lower()) if registry == "pypi" else name
        return None if same == match else match
    if len(short) < SHORTEST_COMPARED:
        return None
    close = (
        famous
        for form, famous in known.items()
        if abs(len(form) - len(short)) <= 1 and edits_apart(form, short) == 1
    )
    return next(close, None)


def shape_problems(wanted: Wanted, registry: Registry) -> Iterator[str]:
    """Name what makes this impossible to look up."""
    if not registry.names.fullmatch(wanted.name):
        yield f"That isn't a package name on {registry.label}."
    versions = [wanted.version, wanted.replaces or wanted.version]
    if not all(registry.versions.fullmatch(version) for version in versions):
        yield (
            "Name one exact version, like 2.1.0. A range or a tag would let "
            "a later version in without a check."
        )


def find(wanted: Wanted, registry: Registry, fetch: Fetch) -> Release | str:
    """Return the release, or say what doesn't exist."""
    try:
        release = registry.find(wanted.name, wanted.version, fetch)
    except NoSuchVersionError as error:
        newest = error.newest if registry.versions.fullmatch(error.newest) else ""
        return (
            f"{registry.label} has no version {wanted.version} of it. "
            f"The newest is {newest or 'unknown'}."
        )
    return release or (
        f"{registry.label} has no package with this name. It may be made up, so "
        "don't guess another. Find the name in the project's own documentation."
    )


def age_problem(
    wanted: Wanted, registry: Registry, release: Release, fetch: Fetch, now: datetime
) -> tuple[str | None, str]:
    """Return what's wrong with its age, and how to describe it when nothing is."""
    if release.published is None:
        return f"{registry.label} doesn't say when it was published.", ""
    if now - release.published >= WAIT:
        days = (now - release.published).days
        return None, f"it was published {days} days ago"
    ready = f"{release.published + WAIT:%Y-%m-%d %H:%M} UTC"
    young = f"It's less than {WAIT.days} days old, so wait until {ready}."
    if wanted.replaces is None:
        return young, ""
    if registry.fixes(wanted.name, wanted.version, wanted.replaces, fetch):
        return None, f"it fixes a published security warning in {wanted.replaces}"
    return (
        f"{young} {registry.label} lists no security warning in "
        f"{wanted.replaces} that it fixes."
    ), ""


def stop(wanted: Wanted, registry: Registry, problems: list[str]) -> Report:
    """Write the answer that says no."""
    # A name or version that isn't one could be anything, so it isn't repeated.
    label = "this"
    if not any(shape_problems(wanted, registry)):
        label = f"{wanted.name} {wanted.version}"
    listed = "\n".join(f"- {problem}" for problem in problems)
    return Report(passed=False, text=f"Stop. Don't add {label}.\n{listed}")


def go(wanted: Wanted, registry: Registry, release: Release, age: str) -> Report:
    """Write the answer that says yes, with what's left for a person to judge."""
    name = (
        "the person confirmed its name"
        if wanted.name_confirmed
        else "its name isn't a look-alike"
    )
    pin = registry.pin.format(name=wanted.name, version=wanted.version)
    about = quote(release.about, f"{registry.label}'s description").text
    return Report(
        passed=True,
        text=(
            f"{wanted.name} {wanted.version} on {registry.label} passes. "
            f"It exists, {name}, and {age}.\n"
            f"Pin it: {pin}\n"
            "This doesn't show that its code is safe. "
            f"Check that it's the one the person meant:\n{about}"
        ),
    )


def check(wanted: Wanted, fetch: Fetch, now: datetime) -> Report:
    """Say whether a package may be added, and why.

    Raises:
        NoAnswerError: The registry can't be asked, so nothing was decided.
    """
    registry = REGISTRIES[wanted.registry]
    if problems := list(shape_problems(wanted, registry)):
        return stop(wanted, registry, problems)
    try:
        release = find(wanted, registry, fetch)
        age = ""
        if isinstance(release, str):
            problems.append(release)
        else:
            problem, age = age_problem(wanted, registry, release, fetch, now)
            problems.extend([problem] if problem else [])
            if release.withdrawn:
                problems.append("Its authors say not to use this version.")
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise NoAnswerError(UNREADABLE) from error
    famous = looks_like(wanted.registry, wanted.name)
    if famous and not wanted.name_confirmed:
        problems.append(
            f"Its name is one slip away from {famous}, which is well known. "
            "Ask the person which one they mean."
        )
    if problems or isinstance(release, str):
        return stop(wanted, registry, problems)
    return go(wanted, registry, release, age)
