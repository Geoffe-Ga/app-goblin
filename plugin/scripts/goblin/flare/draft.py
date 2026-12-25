"""Read the draft of a report: what the person said, and the work that comes of it."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.epic.data import Risk, build_risk
from goblin.flare.check import RISKS, find_problems
from goblin.flare.place import Place, find_place
from goblin.github.client import HelperError
from goblin.spec.words import one_line


class FlareError(HelperError):
    """Nothing was filed, and the message says why."""

    exit_code = 4


@dataclass(frozen=True)
class Piece:
    """What one pull request can build."""

    title: str
    goal: str
    code: tuple[Place, ...]
    done: tuple[str, ...]
    risks: tuple[Risk, ...]


@dataclass(frozen=True)
class Seen:
    """What reading the code and trying the app turned up."""

    repeat: tuple[str, ...]
    expected: str
    actual: str
    unsure: tuple[str, ...]
    # Other issues that whoever builds this should know about.
    related: tuple[int, ...]


@dataclass(frozen=True)
class Report:
    """What the person said, and the work that comes of it."""

    said: str
    kind: str
    priority: str
    # Someone could use it to get in, to see other people's data or to run up a bill.
    is_hole: bool
    whole: Piece
    parts: tuple[Piece, ...]
    seen: Seen

    @property
    def pieces(self) -> tuple[Piece, ...]:
        """Return what gets filed: the parts, or the whole when it's small."""
        return self.parts or (self.whole,)


def read_report(path: Path, app: Path) -> Report:
    """Return the report in a draft.

    Args:
        path: The draft, as JSON.
        app: A clone of the app, at the newest commit of its main branch.

    Raises:
        FlareError: It can't be read, or it isn't whole. It lists every problem.
    """
    try:
        held = json.loads(path.read_bytes())
    except (OSError, ValueError, RecursionError) as error:
        raise FlareError(f"{path} can't be read: {error}") from error
    if problems := [*find_problems(held, app)]:
        lines = "\n".join(f"- {problem}" for problem in problems)
        raise FlareError(f"Fix this in {path} first:\n{lines}")
    return Report(
        said=held["said"].strip(),
        kind=held["kind"],
        priority=held["priority"],
        is_hole=held["hole"],
        whole=_build_piece(held, app),
        parts=tuple(_build_piece(each, app) for each in held.get("parts", ())),
        seen=Seen(
            repeat=_lines_of(held, "repeat"),
            expected=one_line(held.get("expected", "")),
            actual=one_line(held.get("actual", "")),
            unsure=_lines_of(held, "unsure"),
            related=tuple(dict.fromkeys(held.get("related", ()))),
        ),
    )


def _build_piece(held: dict[str, Any], app: Path) -> Piece:
    """Turn data that was checked into one piece of work."""
    return Piece(
        title=one_line(held["title"]),
        goal=one_line(held["goal"]),
        code=tuple(
            place for each in held.get("code", ()) if (place := find_place(app, each))
        ),
        done=_lines_of(held, "done"),
        risks=tuple(map(build_risk, held.get(RISKS, ()))),
    )


def _lines_of(held: dict[str, Any], part: str) -> tuple[str, ...]:
    """Return a list of words, each on a line of its own."""
    return tuple(map(one_line, held.get(part, ())))
