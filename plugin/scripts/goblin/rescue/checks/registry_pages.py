"""Read what npm and PyPI say about a package that's already in use."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any
from urllib.parse import quote as escape

from goblin.safety.registries import (
    NPM,
    PYPI,
    UNREADABLE,
    Fetch,
    NoAnswerError,
    first_unaffected,
)

HOLES_ON_NPM = f"{NPM}/-/npm/v1/security/advisories/bulk"
# Words that stand where a license should be, and don't give one.
NO_LICENSE = re.compile(
    r"\s*(?:unknown|unlicensed|none|custom|proprietary)?\s*", re.IGNORECASE
)
# npm's own form for a license that the package keeps in a file.
IN_A_FILE = re.compile(r"\s*see license\b", re.IGNORECASE)
LICENSED = re.compile(r"License :: (?!Other/).+")


class License(Enum):
    """How plainly a package says what people may do with it."""

    GIVEN = auto()
    IN_A_FILE = auto()
    MISSING = auto()


@dataclass(frozen=True)
class Hole:
    """One published security hole, in a version that's in use."""

    # The versions that close it. There may be none yet.
    closed_in: tuple[str, ...]
    rating: str = ""


@dataclass(frozen=True)
class Page:
    """What a registry says about one version of a package."""

    has_version: bool
    license: License
    # Only PyPI tells these on the same page. For npm, see find_npm_holes.
    holes: tuple[Hole, ...] = ()


def read_page(registry: str, name: str, version: str, fetch: Fetch) -> Page | None:
    """Return what the registry says, or None when there's no such package.

    With no version, or one that the registry doesn't have, it's about the newest.

    Raises:
        NoAnswerError: The registry can't be asked, or its answer makes no sense.
    """
    held = fetch(_address(registry, name, version))
    has_version = held is not None
    if version and not has_version:
        held = fetch(_address(registry, name, ""))
    if held is None:
        return None
    read = _read_npm if registry == "npm" else _read_pypi
    try:
        given, holes = read(held)
    except (AttributeError, KeyError, TypeError) as error:
        raise NoAnswerError(UNREADABLE) from error
    # The newest version's holes say nothing about the one that's in use.
    return Page(has_version, given, holes if version and has_version else ())


def find_npm_holes(
    versions: Mapping[str, str], fetch: Fetch
) -> dict[str, tuple[Hole, ...]]:
    """Return the published holes in one version of each package.

    Raises:
        NoAnswerError: npm can't be asked, or its answer makes no sense.
    """
    held = fetch(HOLES_ON_NPM, {name: [each] for name, each in versions.items()})
    try:
        return {
            name: tuple(
                Hole(
                    tuple(first_unaffected(warning["vulnerable_versions"])),
                    str(warning.get("severity")),
                )
                for warning in warnings
            )
            for name, warnings in (held or {}).items()
            if name in versions and warnings
        }
    except (AttributeError, KeyError, TypeError) as error:
        raise NoAnswerError(UNREADABLE) from error


def _address(registry: str, name: str, version: str) -> str:
    """Return the page of one version, or of the newest."""
    if registry == "npm":
        return f"{NPM}/{escape(name, safe='@')}/{version or 'latest'}"
    return f"{PYPI}/{name}/{version}/json" if version else f"{PYPI}/{name}/json"


def _read_npm(held: dict[str, Any]) -> tuple[License, tuple[Hole, ...]]:
    """Look for an npm package's license, in today's form or the old one."""
    given = held.get("license") or held.get("licenses")
    listed = given if isinstance(given, list) else [given]
    names = [each.get("type") if isinstance(each, dict) else each for each in listed]
    return _judge_license(names), ()


def _read_pypi(held: dict[str, Any]) -> tuple[License, tuple[Hole, ...]]:
    """Look for a Python package's license in its three places, and for its holes."""
    info = held["info"]
    names = [
        info.get("license_expression"),
        info.get("license"),
        *filter(LICENSED.fullmatch, info.get("classifiers") or []),
    ]
    holes = tuple(
        Hole(tuple(warning["fixed_in"]))
        for warning in held.get("vulnerabilities") or []
        if not warning.get("withdrawn")
    )
    return _judge_license(names), holes


def _judge_license(names: list[object]) -> License:
    """Tell a license from a word that only stands in its place."""
    given = [n for n in names if isinstance(n, str) and not NO_LICENSE.fullmatch(n)]
    if not given:
        return License.MISSING
    if all(IN_A_FILE.match(name) for name in given):
        return License.IN_A_FILE
    return License.GIVEN
