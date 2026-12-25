"""Read the draft of a report, and check that a fresh thread could work from it.

The person said one sentence. The rest comes from reading the code, so each line of
code in the draft has to be in the app the way it's written there.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.epic.data import LONGEST_TITLE
from goblin.github.client import HelperError
from goblin.scans.finding import Finding, find_line
from goblin.spec.words import check_lines, check_parts, one_line, part_of

BUG, FEATURE = "bug", "feature"
PRIORITIES = ("P0", "P1", "P2", "P3")
# More than this can't be read in one sitting, so it's built in steps.
MOST_LINES = 300
FEWEST_PARTS, MOST_PARTS = 2, 5
# Every issue has these. A split report has them once for each part.
PIECE_WORDS = ("title", "goal")
PIECE_LISTS = ("code", "done", "lines")
REPORT_LISTS = ("kind", "priority", "hole", "unsure", "related", "parts")
BUG_WORDS = ("expected", "actual")


class FlareError(HelperError):
    """Nothing was filed, and the message says why."""

    exit_code = 4


@dataclass(frozen=True)
class Place:
    """One line of the app's code, where it is now."""

    file: str
    line: int
    code: str


@dataclass(frozen=True)
class Piece:
    """What one pull request can build."""

    title: str
    goal: str
    code: tuple[Place, ...]
    done: tuple[str, ...]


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
    if problems := [*_check(held, app)]:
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
            Place(each["file"], _find(app, each) or each["line"], each["code"].strip())
            for each in held.get("code", ())
        ),
        done=_lines_of(held, "done"),
    )


def _lines_of(held: dict[str, Any], part: str) -> tuple[str, ...]:
    """Return a list of words, each on a line of its own."""
    return tuple(map(one_line, held.get(part, ())))


def _check(held: Any, app: Path) -> Iterator[str]:
    """Say everything that's wrong with a draft."""
    parts = part_of(held, "parts", [])
    is_bug = part_of(held, "kind") == BUG
    yield from check_parts(
        held,
        "The draft",
        words=("said", *PIECE_WORDS, *(BUG_WORDS if is_bug else ())),
        others=(*PIECE_LISTS, *REPORT_LISTS, *(("repeat",) if is_bug else ())),
    )
    yield from _check_choices(held)
    for part in ("repeat", "unsure"):
        yield from check_lines(part_of(held, part, []), part, "The draft")
    if is_bug and not part_of(held, "repeat"):
        yield 'A bug needs "repeat", the steps that show it.'
    if is_bug and not part_of(held, "code"):
        yield 'A bug needs "code", with the line where it goes wrong first.'
    if not _are_numbers(part_of(held, "related", [])):
        yield 'The draft needs "related" to be a list of issue numbers.'
    yield from _check_piece(held, "The draft", app, is_split=bool(parts))
    if parts:
        yield from _check_split(parts, app)


def _check_choices(held: Any) -> Iterator[str]:
    """Say which choice is missing, or isn't one of those there are."""
    for part, choices in (("kind", (BUG, FEATURE)), ("priority", PRIORITIES)):
        if part_of(held, part) not in choices:
            yield f'The draft needs "{part}", one of {", ".join(choices)}.'
    if not isinstance(part_of(held, "hole"), bool):
        yield (
            'The draft needs "hole", true or false: could someone use this to get in, '
            "to see other people's data or to run up a bill? When in doubt, it's true."
        )


def _check_split(parts: Any, app: Path) -> Iterator[str]:
    """Say what's wrong with the parts of a report that's too big for one issue."""
    if not isinstance(parts, list) or not FEWEST_PARTS <= len(parts) <= MOST_PARTS:
        yield (
            f'"parts" has to be a list of {FEWEST_PARTS} to {MOST_PARTS}, in the order '
            "they get built. Something bigger is a new feature for the plan."
        )
        return
    for number, part in enumerate(parts, 1):
        where = f"Part {number}"
        yield from check_parts(part, where, words=PIECE_WORDS, others=PIECE_LISTS)
        yield from _check_piece(part, where, app, is_split=False)


def _check_piece(held: Any, where: str, app: Path, *, is_split: bool) -> Iterator[str]:
    """Say what's wrong with something that becomes an issue of its own."""
    if len(str(part_of(held, "title"))) > LONGEST_TITLE:
        yield f"{where} needs a title of {LONGEST_TITLE} characters at most."
    done = part_of(held, "done", [])
    yield from check_lines(done, "done", where)
    if not done and not is_split:
        yield f'{where} needs "done", what somebody can check when it\'s finished.'
    lines = part_of(held, "lines")
    # To Python, true is a number.
    if not is_split and (not isinstance(lines, int) or lines is True or lines < 1):
        yield f'{where} needs "lines", about how many lines of code will change.'
    elif not is_split and lines > MOST_LINES:
        yield (
            f'{where} is too big for one pull request. Split it into "parts" of '
            f"{MOST_LINES} lines at most, each of them useful by itself."
        )
    yield from _check_code(part_of(held, "code", []), where, app)


def _check_code(code: Any, where: str, app: Path) -> Iterator[str]:
    """Say which line of code isn't in the app."""
    if not isinstance(code, list):
        yield f'{where} needs "code" to be a list.'
        return
    for number, each in enumerate(code, 1):
        spot = f"{where}, code {number}"
        problems = [*check_parts(each, spot, words=("file", "code"), others=("line",))]
        yield from problems
        if not problems and _find(app, each) is None:
            yield (
                f"{spot} isn't in the app. Copy one whole line from the file as it is "
                "now, and name the file from the top of the repo."
            )


def _are_numbers(held: Any) -> bool:
    """Say whether this is a list of issue numbers."""
    return isinstance(held, list) and all(
        isinstance(each, int) and each is not True and each > 0 for each in held
    )


def _find(app: Path, held: dict[str, Any]) -> int | None:
    """Return the line that some code is on now."""
    line = held.get("line")
    place = Place(held["file"], line if isinstance(line, int) else 1, held["code"])
    return find_line(app, as_finding(place))


def as_finding(place: Place) -> Finding:
    """Look at a place the way a scan does, so both give it the same name."""
    return Finding("", place.file, place.line, place.code, "", "", "", hole=False)
