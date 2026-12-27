"""Read a spec's data: its features, where each came from, and five sizes."""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.decide.sheet import ID
from goblin.scope.from_code import Today, build_today, check_smallest, check_today
from goblin.scope.words import names_only_technology
from goblin.spec.facts import Fact, build_fact, check_facts
from goblin.spec.gaps import Gaps, build_gaps, check_gaps
from goblin.spec.needs import Need, build_need, check_needed, check_needs
from goblin.spec.stops import STOPS
from goblin.spec.uses import add_hosting, check_server, check_uses
from goblin.spec.words import check_lines, check_parts, has_words, one_line, part_of
from goblin.state.look import PLANNING_FOLDER

ORIGINS = ("asked", "needed", "added")
ANSWER_ID = re.compile(r"A[1-9]\d*")


class SpecError(Exception):
    """Nothing was written, and this says why."""


@dataclass(frozen=True)
class Size:
    """What one stop adds to the stop before it.

    The issues are the feature's total at this stop, not only the new ones. What it
    runs on costs money each month, and is empty for most of them.
    """

    adds: tuple[str, ...]
    done: tuple[str, ...]
    issues: int
    risk: str
    uses: tuple[str, ...] = ()


@dataclass(frozen=True)
class Feature:
    """One thing a person could name, and could ask to leave out.

    What was asked for lands at one stop. The pick is the stop the goblin would
    build, and why. It carries out answers and decisions, and rests on choices that
    the goblin made by itself, each named by its ID.
    """

    id: str
    name: str
    origin: str
    quote: str
    asks_for: str
    pick: str
    why: str
    needs: tuple[Need, ...]
    carries_out: tuple[str, ...]
    rests_on: tuple[str, ...]
    today: Today | None
    sizes: tuple[Size, ...]


@dataclass(frozen=True)
class Spec:
    """The widest useful version of an app."""

    title: str
    summary: str
    facts: tuple[Fact, ...]
    gaps: Gaps
    features: tuple[Feature, ...]
    # Without one, only the sizes that run on something keep the app online.
    has_server: bool = True

    @property
    def version(self) -> str:
        """Return a short name for all the sizes there are to choose from.

        A brief brings it back, so choices about other sizes can be told apart.
        """
        return _name_it([[each.id, self.version_of(each)] for each in self.features])

    def version_of(self, feature: Feature) -> str:
        """Return a short name for the sizes of one feature.

        The choice is tied to it, so it covers what a choice is about: what each size
        adds, how much work that is, what it leaves open and which other feature it
        needs. A fact, a reason, a "done means" or the page's own words can change
        without it.
        """
        needs = [[each.feature, each.since, each.at_least] for each in feature.needs]
        sizes = [[each.adds, each.issues, each.risk] for each in feature.sizes]
        start = [feature.name, feature.pick, self.now(feature)]
        return _name_it([start, needs, sizes])

    @property
    def has_decisions(self) -> bool:
        """Say whether any feature leads to the decisions, next to the answers."""
        return any(
            feature.rests_on or not all(map(ANSWER_ID.fullmatch, feature.carries_out))
            for feature in self.features
        )

    @property
    def is_in_code(self) -> bool:
        """Say whether this is about an app that's already there."""
        return any(feature.today for feature in self.features)

    def now(self, feature: Feature) -> str:
        """Return the size a feature has before anyone chooses one.

        A new app has nothing yet, so it's the biggest one, which the spec holds.
        """
        if feature.today:
            return feature.today.size
        return STOPS[0] if self.is_in_code else STOPS[-1]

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
    has_server = held.get("own_server", True)
    return Spec(
        title=one_line(held["title"]),
        summary=one_line(held["summary"]),
        facts=tuple(map(build_fact, held["facts"])),
        gaps=build_gaps(held.get("gaps", {})),
        features=tuple(
            Feature(
                id=each["id"],
                name=one_line(each["name"]),
                origin=each["origin"],
                quote=one_line(each.get("quote", "")),
                # Nobody asked for an added one, so its ask lands at the smallest.
                asks_for=STOPS[0] if each["origin"] == "added" else each["asks_for"],
                pick=each["pick"],
                why=one_line(each["why"]),
                needs=tuple(map(build_need, each.get("needs", []))),
                carries_out=tuple(each.get("carries_out", ())),
                rests_on=tuple(each.get("rests_on", ())),
                today=build_today(each.get("today")),
                sizes=tuple(
                    Size(
                        adds=tuple(map(one_line, size["adds"])),
                        done=tuple(map(one_line, size.get("done", []))),
                        issues=size["issues"],
                        risk=one_line(size.get("risk", "")),
                        uses=_read_uses(size, has_server=has_server),
                    )
                    for size in each["sizes"]
                ),
            )
            for each in held["features"]
        ),
        has_server=has_server,
    )


def _read_uses(size: dict[str, Any], *, has_server: bool) -> tuple[str, ...]:
    """Return what one size runs on, with the hosting where it brings that."""
    uses = tuple(size.get("uses", ()))
    return uses if has_server else add_hosting(uses)


def _check_spec(held: Any) -> Iterator[str]:
    """Say everything that's wrong with a spec's data."""
    yield from check_parts(
        held,
        "The spec",
        words=("title", "summary"),
        others=("facts", "gaps", "features", "own_server"),
    )
    yield from check_facts(part_of(held, "facts"))
    yield from check_gaps(part_of(held, "gaps", {}))
    features = part_of(held, "features")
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
    yield from check_needed(features)
    yield from check_server(part_of(held, "own_server", True), features)
    yield from check_smallest(features)


def _twice(features: list[Any], part: str) -> Iterator[tuple[str, int]]:
    """Yield the words that more than one feature has in a part, and how many do."""
    held = filter(has_words, (part_of(each, part) for each in features))
    for words, times in Counter(map(one_line, held)).items():
        if times > 1:
            yield words, times


def _check_feature(held: Any, where: str) -> Iterator[str]:
    """Say what's wrong with one feature."""
    yield from check_parts(
        held,
        where,
        words=("name", "why"),
        may=("quote",),
        others=(
            "id",
            "origin",
            "asks_for",
            "pick",
            "carries_out",
            "rests_on",
            "needs",
            "today",
            "sizes",
        ),
    )
    if not re.fullmatch(ID, str(part_of(held, "id"))):
        yield f"{where} needs an ID of small letters, digits and hyphens."
    origin = part_of(held, "origin")
    if origin not in ORIGINS:
        yield f'{where} needs an "origin": {", ".join(ORIGINS)}.'
    if origin == "asked" and not part_of(held, "quote"):
        yield f'{where} was asked for, so it needs the "quote" that asks for it.'
    yield from _check_stops(held, where)
    yield from check_needs(part_of(held, "needs", []), where)
    yield from check_today(part_of(held, "today"), where)
    yield from check_lines(part_of(held, "carries_out", []), "carries_out", where)
    yield from _check_ids(part_of(held, "rests_on", []), where)
    sizes = part_of(held, "sizes")
    if not isinstance(sizes, list) or len(sizes) != len(STOPS):
        yield f"{where} needs five sizes: {', '.join(STOPS)}."
        return
    yield from _check_sizes(sizes, where)


def _check_ids(names: Any, where: str) -> Iterator[str]:
    """Say whether a name can't be one of the goblin's own choices.

    The check for ones that aren't listed would read over it on the page.
    """
    if not isinstance(names, list) or not all(
        isinstance(name, str) and re.fullmatch(ID, name) for name in names
    ):
        yield f'{where} needs "rests_on" to be a list of IDs, like "hosting".'


def _check_stops(held: Any, where: str) -> Iterator[str]:
    """Say whether a feature names a stop that isn't one."""
    names = ", ".join(STOPS)
    if part_of(held, "pick") not in STOPS:
        yield f'{where} needs a "pick": {names}.'
    asks_for = part_of(held, "asks_for")
    if part_of(held, "origin") == "added":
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
        yield from check_parts(
            size, spot, may=("risk",), others=("adds", "done", "issues", "uses")
        )
        yield from check_uses(part_of(size, "uses", []), spot)
        adds, done = part_of(size, "adds", []), part_of(size, "done", [])
        yield from check_lines(adds, "adds", spot)
        yield from check_lines(done, "done", spot)
        yield from _check_words(adds, spot)
        if not adds and stop != STOPS[0]:
            yield f"{spot} adds nothing. Say what it has that the size before hasn't."
        # Any size may be the one they pick, so the smallest needs a line already.
        has_done = has_done or bool(done)
        if adds and not has_done:
            yield f'{spot} has no "done means" line, and no smaller size has one.'
            has_done = True
        issues = part_of(size, "issues")
        # To Python, true is a number.
        if not isinstance(issues, int) or issues is True or issues < before:
            yield f'{spot} needs "issues", a whole number of {before} or more.'
        else:
            before = issues


def _name_it(held: list[Any]) -> str:
    """Return a short name for exactly this data."""
    return hashlib.sha256(json.dumps(held).encode()).hexdigest()[:16]


def _check_words(adds: Any, spot: str) -> Iterator[str]:
    """Say which lines tell what a size is made of, and not what it's good for."""
    for line in adds if isinstance(adds, list) else []:
        if has_words(line) and names_only_technology(line):
            yield (
                f'{spot} only names technology: "{one_line(line)}" '
                "Say what someone could do or see then."
            )


def _name_of(feature: Any, number: int) -> str:
    """Return what to call a feature in a message."""
    name = part_of(feature, "name")
    return one_line(name) if has_words(name) else f"Feature {number}"
