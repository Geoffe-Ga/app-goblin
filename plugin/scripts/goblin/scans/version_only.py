"""Tell an update that only changes a version from one that changes more.

It reads the files before and after, and knows three kinds. Anything it doesn't know
isn't "only a version", so the person looks at it.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

PINNED = re.compile(
    r"(?P<name>[A-Za-z0-9][\w.-]*(?:\[[\w., -]*\])?)==(?P<version>[\w.!+]+)"
    r"(?P<rest>\s*(?:;[^\\#]*)?(?:#.*)?)",
    re.ASCII,
)
REQUIREMENTS = re.compile(r"requirements[\w.-]*\.txt", re.ASCII)
RANGE = re.compile(
    r"(?P<sign>[\^~=]?)(?P<version>\d+\.\d+\.\d+(?:-[\w.-]+)?)", re.ASCII
)
SECTIONS = frozenset(
    {"dependencies", "devDependencies", "optionalDependencies", "peerDependencies"}
)
# What a new version changes about a package in npm's lock file, and no more.
LOCKED = frozenset({"version", "resolved", "integrity"})
ADDRESS = "https://registry.npmjs.org/{}/-/{}-{}.tgz"

UNKNOWN = "{} isn't a list of packages that can be compared"
MORE = "{} changes more than a version"


class MoreThanAVersionError(Exception):
    """The change does something else too, or nobody can tell."""


@dataclass(frozen=True)
class Update:
    """One package that goes from one exact version to another."""

    registry: str
    name: str
    old: str
    new: str


def find_updates(name: str, before: str, after: str) -> set[Update]:
    """Return the updates in one file.

    Raises:
        MoreThanAVersionError: The file changes in any other way too.
    """
    kind = PurePosixPath(name).name
    try:
        if REQUIREMENTS.fullmatch(kind):
            found = set(_in_requirements(before, after))
        elif kind == "package.json":
            found = set(_in_ranges(json.loads(before), json.loads(after)))
        elif kind == "package-lock.json":
            found = set(_in_lock(json.loads(before), json.loads(after)))
        else:
            raise MoreThanAVersionError(UNKNOWN.format(name))
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError) as error:
        raise MoreThanAVersionError(MORE.format(name)) from error
    if not found:
        raise MoreThanAVersionError(MORE.format(name))
    return found


def _in_requirements(before: str, after: str) -> Iterator[Update]:
    """Compare two requirements files line by line."""
    pairs = zip(before.split("\n"), after.split("\n"), strict=True)
    for old_line, new_line in pairs:
        if old_line == new_line:
            continue
        old, new = PINNED.fullmatch(old_line), PINNED.fullmatch(new_line)
        if not old or not new:
            raise ValueError(new_line)
        _same((old["name"], old["rest"]), (new["name"], new["rest"]))
        name = old["name"].partition("[")[0]
        yield Update("pypi", name, old["version"], new["version"])


def _in_ranges(before: dict[str, Any], after: dict[str, Any]) -> Iterator[Update]:
    """Compare what two package.json files ask for."""
    _same(*({k: v for k, v in e.items() if k not in SECTIONS} for e in (before, after)))
    for section in sorted(SECTIONS):
        asked, asks = before.get(section, {}), after.get(section, {})
        for name in _changed(asked, asks):
            old, new = RANGE.fullmatch(asked[name]), RANGE.fullmatch(asks[name])
            if not old or not new:
                raise ValueError(name)
            _same(old["sign"], new["sign"])
            yield Update("npm", name, old["version"], new["version"])


def _in_lock(before: dict[str, Any], after: dict[str, Any]) -> Iterator[Update]:
    """Compare two of npm's lock files."""
    _same(*({k: v for k, v in e.items() if k != "packages"} for e in (before, after)))
    for place in _changed(before["packages"], after["packages"]):
        old, new = before["packages"][place], after["packages"][place]
        if not place:
            yield from _in_ranges(old, new)
            continue
        _same(*({k: v for k, v in e.items() if k not in LOCKED} for e in (old, new)))
        name = place.rpartition("node_modules/")[2]
        short = name.rpartition("/")[2]
        # Another address would bring in another package under the same name.
        _same(new["resolved"], ADDRESS.format(name, short, new["version"]))
        yield Update("npm", name, old["version"], new["version"])


def _changed(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """Return the names whose value changed, when no name came or went."""
    _same(before.keys(), after.keys())
    return [name for name in before if before[name] != after[name]]


def _same(before: object, after: object) -> None:
    """Refuse a difference anywhere but in a version."""
    if before != after:
        raise ValueError(after)
