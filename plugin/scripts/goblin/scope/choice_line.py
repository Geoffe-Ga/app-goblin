"""Read the one line of data that the scope slider puts at the top of a brief.

It holds every choice, so it can stand in for a brief that's too long to copy whole.
"""

import json
import re
from collections.abc import Iterable
from typing import Any, NamedTuple

from goblin.spec.data import SpecError
from goblin.spec.stops import STOPS

LINE = re.compile(r"<!--\s*choices (\{.*\})\s*-->")
DAMAGED = (
    "The line with the choices is damaged. Copy it again, from <!-- choices to -->."
)


class Held(NamedTuple):
    """What the line says about one feature."""

    id: str
    stop: str
    note: str
    is_chosen: bool


class Line(NamedTuple):
    """The choices, the spec they're about and the total that the person saw."""

    work: str
    total: int
    choices: tuple[Held, ...]
    note: str


def find_lines(lines: Iterable[str]) -> list[str]:
    """Return the lines that hold choices as data."""
    return [line for line in lines if LINE.fullmatch(line)]


def read_line(line: str) -> Line:
    """Return what one of those lines holds.

    Raises:
        SpecError: Part of it is missing or changed.
    """
    try:
        held = json.loads(line[line.index("{") : line.rindex("}") + 1])
        found = Line(
            work=_take(held, "work", str),
            total=_take(held, "total", int),
            choices=tuple(_read_choice(each) for each in _take(held, "features", list)),
            note=_take(held, "notes", str).strip(),
        )
    except (ValueError, KeyError, TypeError, IndexError) as error:
        raise SpecError(DAMAGED) from error
    return found


def _read_choice(held: Any) -> Held:
    """Return the choice for one feature. The page counts the sizes from 1."""
    place = _take(held, "stop", int)
    return Held(
        id=_take(held, "id", str),
        stop=STOPS[range(1, len(STOPS) + 1).index(place)],
        note=" ".join(_take({"note": ""} | held, "note", str).split()),
        is_chosen=not _take({"untouched": False} | held, "untouched", bool),
    )


def _take(held: Any, key: str, kind: type) -> Any:
    """Return a value of exactly this kind."""
    value = held[key]
    if type(value) is not kind:
        raise TypeError(key)
    return value
