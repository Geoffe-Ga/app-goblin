"""Read a spec's data: its features, where each came from, and five sizes."""

import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.decide.sheet import ID
from goblin.state.look import PLANNING_FOLDER

# The scope slider's five stops, smallest first.
STOPS = ("Skeletal", "Lean", "Solid", "Thorough", "Bloated")
ORIGINS = ("asked", "needed", "added")


class SpecError(Exception):
    """Nothing was written, and this says why."""


@dataclass(frozen=True)
class Size:
    """What one stop adds to the stop before it.

    The issues are the feature's total at this stop, not only the new ones.
    """

    adds: tuple[str, ...]
    done: tuple[str, ...]
    issues: int
    risk: str


@dataclass(frozen=True)
class Feature:
    """One thing a person could name, and could ask to leave out.

    What was asked for lands at one stop. The pick is the stop the goblin would
    build, and why.
    """

    id: str
    name: str
    origin: str
    quote: str
    asks_for: str
    pick: str
    why: str
    sizes: tuple[Size, ...]


@dataclass(frozen=True)
class Spec:
    """The widest useful version of an app."""

    title: str
    summary: str
    features: tuple[Feature, ...]

    @property
    def widest(self) -> int:
        """Return the issues it would take with every feature at its biggest."""
        return sum(feature.sizes[-1].issues for feature in self.features)

    @property
    def picked(self) -> int:
        """Return the issues it would take with the goblin's picks."""
        return sum(
            feature.sizes[STOPS.index(feature.pick)].issues for feature in self.features
        )


def spec_path(app: Path) -> Path:
    """Return where an app keeps its spec's data."""
    return app / PLANNING_FOLDER / "spec.json"


def read_spec(app: Path) -> Spec:
    """Return an app's spec.

    Raises:
        SpecError: It isn't there or isn't whole. The message lists every problem.
        OSError: It can't be read.
    """
    path = spec_path(app)
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise SpecError(f"There's no {path}. Write the spec's data first.") from error
    except ValueError as error:
        raise SpecError(f"{path} can't be read: {error}") from error
    if problems := list(_check_spec(held)):
        lines = "\n".join(f"- {problem}" for problem in problems)
        raise SpecError(f"Fix this in {path} first:\n{lines}")
    return _build(held)


def _build(held: dict[str, Any]) -> Spec:
    """Turn data that was checked into a spec."""
    return Spec(
        title=_one_line(held["title"]),
        summary=_one_line(held["summary"]),
        features=tuple(
            Feature(
                id=each["id"],
                name=_one_line(each["name"]),
                origin=each["origin"],
                quote=_one_line(each.get("quote", "")),
                asks_for=each.get("asks_for", STOPS[0]),
                pick=each["pick"],
                why=_one_line(each["why"]),
                sizes=tuple(
                    Size(
                        adds=tuple(map(_one_line, size["adds"])),
                        done=tuple(map(_one_line, size.get("done", []))),
                        issues=size["issues"],
                        risk=_one_line(size.get("risk", "")),
                    )
                    for size in each["sizes"]
                ),
            )
            for each in held["features"]
        ),
    )


def _one_line(words: str) -> str:
    """Put words on one line, so they can't start a heading or a new part."""
    return " ".join(words.split())


def _check_spec(held: Any) -> Iterator[str]:
    """Say everything that's wrong with a spec's data."""
    yield from _check_parts(
        held, "The spec", words=("title", "summary"), others=("features",)
    )
    features = _part(held, "features")
    if not isinstance(features, list) or not features:
        yield "The spec needs a list of features."
        return
    for number, feature in enumerate(features, 1):
        yield from _check_feature(feature, _name_of(feature, number))
    yield from (
        f"{each} is the ID of {n} features." for each, n in _twice(features, "id")
    )
    # The choices from the slider come back under the names people see.
    yield from (
        f"{n} features are called {each}. Give each its own name."
        for each, n in _twice(features, "name")
    )


def _twice(features: list[Any], part: str) -> Iterator[tuple[str, int]]:
    """Yield the words that more than one feature has in a part, and how many do."""
    held = filter(_has_words, (_part(each, part) for each in features))
    for words, times in Counter(map(_one_line, held)).items():
        if times > 1:
            yield words, times


def _check_feature(held: Any, where: str) -> Iterator[str]:
    """Say what's wrong with one feature."""
    yield from _check_parts(
        held,
        where,
        words=("id", "name", "origin", "pick", "why"),
        may=("quote", "asks_for"),
        others=("sizes",),
    )
    if not re.fullmatch(ID, str(_part(held, "id"))):
        yield f"{where} needs an ID of small letters, digits and hyphens."
    origin = _part(held, "origin")
    if origin not in ORIGINS:
        yield f'{where} needs an "origin": {", ".join(ORIGINS)}.'
    if origin == "asked" and not _part(held, "quote"):
        yield f'{where} was asked for, so it needs the "quote" that asks for it.'
    yield from _check_stops(held, where)
    sizes = _part(held, "sizes")
    if not isinstance(sizes, list) or len(sizes) != len(STOPS):
        yield f"{where} needs five sizes: {', '.join(STOPS)}."
        return
    yield from _check_sizes(sizes, where)


def _check_stops(held: Any, where: str) -> Iterator[str]:
    """Say whether a feature names a stop that isn't one."""
    names = ", ".join(STOPS)
    if _part(held, "pick") not in STOPS:
        yield f'{where} needs a "pick": {names}.'
    asks_for = _part(held, "asks_for")
    if _part(held, "origin") == "added":
        if asks_for is not None:
            yield f'{where} was added, so nobody asked for it. Take out "asks_for".'
    elif asks_for not in STOPS:
        yield f'{where} needs "asks_for", the size they asked for: {names}.'


def _check_sizes(sizes: list[Any], where: str) -> Iterator[str]:
    """Say what's wrong with a feature's five sizes."""
    before = 0
    has_done = False
    for stop, size in zip(STOPS, sizes, strict=True):
        spot = f"{where}, {stop}"
        yield from _check_parts(
            size, spot, may=("risk",), others=("adds", "done", "issues")
        )
        adds, done = _part(size, "adds", []), _part(size, "done", [])
        yield from _check_lines(adds, "adds", spot)
        yield from _check_lines(done, "done", spot)
        if not adds and stop != STOPS[0]:
            yield f"{spot} adds nothing. Say what it has that the size before hasn't."
        # Any size may be the one they pick, so the smallest needs a line already.
        has_done = has_done or bool(done)
        if adds and not has_done:
            yield f'{spot} has no "done means" line, and no smaller size has one.'
            has_done = True
        issues = _part(size, "issues")
        # To Python, true is a number.
        if not isinstance(issues, int) or issues is True or issues < before:
            yield f'{spot} needs "issues", a whole number of {before} or more.'
        else:
            before = issues


def _check_lines(lines: Any, part: str, spot: str) -> Iterator[str]:
    """Say whether a part is anything but a list of words."""
    if not isinstance(lines, list) or not all(map(_has_words, lines)):
        yield f'{spot} needs "{part}" to be a list of sentences.'


def _check_parts(
    held: Any,
    where: str,
    *,
    words: tuple[str, ...] = (),
    may: tuple[str, ...] = (),
    others: tuple[str, ...] = (),
) -> Iterator[str]:
    """Say which parts hold no words, and which ones nothing would read."""
    if not isinstance(held, dict):
        yield f"{where} has to be an object with named parts."
        return
    for part in (*words, *(each for each in may if each in held)):
        if not _has_words(held.get(part)):
            yield f'{where} needs words in "{part}".'
    for part in sorted(held.keys() - {*words, *may, *others}):
        yield f'{where} has a part called "{part}", and nothing reads that.'


def _has_words(held: object) -> bool:
    """Say whether this is text with something in it."""
    return isinstance(held, str) and bool(held.strip())


def _part(held: Any, part: str, otherwise: object = None) -> Any:
    """Return one part, also when there's nothing to take it from."""
    return held.get(part, otherwise) if isinstance(held, dict) else otherwise


def _name_of(feature: Any, number: int) -> str:
    """Return what to call a feature in a message."""
    name = _part(feature, "name")
    return _one_line(name) if _has_words(name) else f"Feature {number}"
