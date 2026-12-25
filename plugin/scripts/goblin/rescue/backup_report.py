"""Say what's in a backup and what isn't, in words that a person can act on."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from goblin.rescue.files import Place
from goblin.rescue.tables import Rows
from goblin.safety.quote import show_hidden

APP, DATA = "app", "data"
FILE, PROGRAM, FOLDER, LINK = "file", "program", "folder", "link"

# What each path holds: its kind, then its fingerprint or where the link goes.
Held = dict[str, list[str]]
# The rows of each table in each file. None is a file that only its database reads.
Counted = dict[str, Rows | None]

# A path's kind, and its fingerprint or where the link goes.
PAIR = 2
NOT_A_BACKUP = "this isn't what a backup says about itself"
NO_TABLES = "- No information from a database."
COMPARE = (
    "Compare each count with what the builder shows. An export can stop early, and "
    "this can't see that."
)
GET_THEM = (
    "Export each one as a CSV file and make a new backup. A file with another name can "
    "say its table in front, like --data members=export.csv. If the person says that a "
    "table holds nothing worth keeping, name it with --without."
)
NOT_IN_IT = (
    "Files that people uploaded and settings kept at a host aren't in it, unless "
    "they're named above."
)


@dataclass(frozen=True)
class Contents:
    """What a backup says about itself."""

    held: Held
    rows: Counted
    missing: list[str]
    without: list[str]


@dataclass(frozen=True)
class Report:
    """The answer, and the words that explain it."""

    passed: bool
    text: str


def read_contents(raw: bytes) -> Contents:
    """Read what a backup says about itself.

    Raises:
        TypeError: It holds other kinds of values than a backup does.
        ValueError: It can't be read at all.
    """
    said = Contents(**json.loads(raw))
    held, rows = _values(said.held), _values(said.rows)
    if not (
        all(_is_words(each) and len(each) == PAIR for each in held)
        and all(each is None or _is_counts(each) for each in rows)
        and _is_words(said.missing)
        and _is_words(said.without)
    ):
        raise TypeError(NOT_A_BACKUP)
    return said


def _values(held: Any) -> list[Any]:
    """Return what's under each name, and refuse anything without names."""
    if not isinstance(held, dict):
        raise TypeError(NOT_A_BACKUP)
    return list(held.values())


def _is_words(held: Any) -> bool:
    """Say whether something is a list of words."""
    return isinstance(held, list) and all(isinstance(each, str) for each in held)


def _is_counts(held: Any) -> bool:
    """Say whether something is a whole number for each name."""
    # Python takes true for a 1, and it's no count.
    return isinstance(held, dict) and all(
        isinstance(n, int) and not isinstance(n, bool) for n in held.values()
    )


def write_report(contents: Contents, opening: str) -> Report:
    """Say what's in a backup, and stop at a table that's missing."""
    lines = [f"{opening}: {_describe_app(contents.held)}", *_describe_rows(contents)]
    if contents.without:
        lines.append(f"- Left out on purpose: {', '.join(contents.without)}")
    if contents.missing:
        missing = ", ".join(contents.missing)
        lines += [f"Not complete, so change nothing. Missing: {missing}.", GET_THEM]
    if any(name.startswith(f"{DATA}/") for name in contents.rows):
        lines.append(COMPARE)
    lines.append(NOT_IN_IT)
    return Report(not contents.missing, "\n".join(map(show_hidden, lines)))


def _describe_app(held: Held) -> str:
    """Count the app's files, and say whether its history is there."""
    git = f"{APP}/.git"
    files = [
        name
        for name, (kind, _) in held.items()
        if kind in {FILE, PROGRAM} and name.startswith(f"{APP}/")
    ]
    own = sum(not name.startswith(f"{git}/") for name in files)
    return (
        f"{own} files of the app, {'with' if git in held else 'without'} its history."
    )


def _describe_rows(contents: Contents) -> Iterator[str]:
    """Count the rows of each table, and never show one."""
    for path, rows in contents.rows.items():
        if rows is None:
            yield (
                f"- {Place(path)}: kept as it is. It couldn't be read here, so it "
                "doesn't count as proof."
            )
        else:
            named = ", ".join(f"{name} {count}" for name, count in rows.items())
            yield f"- {Place(path)}, rows in each table: {named or 'no table'}"
    if not contents.rows:
        yield NO_TABLES
