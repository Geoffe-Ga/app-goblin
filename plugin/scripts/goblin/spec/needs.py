"""Keep which features need another one to work, or to be safe."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from goblin.spec.stops import STOPS
from goblin.spec.words import check_parts, one_line, part_of

# The smallest size of another feature is always there, so nobody can need it.
ENOUGH = STOPS[1:]


@dataclass(frozen=True)
class Need:
    """What a feature needs from another one, once it has a certain size.

    since is the smallest size that needs it, and at_least the smallest size of
    the other feature that's enough.
    """

    feature: str
    since: str
    at_least: str
    why: str


def build_need(held: dict[str, str]) -> Need:
    """Turn data that was checked into a need."""
    return Need(held["feature"], held["from"], held["at_least"], one_line(held["why"]))


def check_needs(needs: Any, where: str) -> Iterator[str]:
    """Say what's wrong with the list of what one feature needs."""
    if not isinstance(needs, list):
        yield f'{where} needs "needs" to be a list. Leave it out if there are none.'
        return
    for number, need in enumerate(needs, 1):
        spot = f"{where}, need {number}"
        yield from check_parts(
            need, spot, words=("feature", "why"), others=("from", "at_least")
        )
        for part, stops in (("from", STOPS), ("at_least", ENOUGH)):
            if part_of(need, part) not in stops:
                yield f'{spot} needs "{part}": {", ".join(stops)}.'


def check_needed(features: list[Any]) -> Iterator[str]:
    """Say which needs lead nowhere, and which picks don't fit together."""
    picks = {str(part_of(each, "id")): part_of(each, "pick") for each in features}
    for feature in features:
        needs = part_of(feature, "needs", [])
        for need in needs if isinstance(needs, list) else []:
            here, there = str(part_of(feature, "id")), str(part_of(need, "feature"))
            if there not in picks or there == here:
                yield f"{here} needs {there}, and that isn't another feature's ID."
            elif part_of(need, "from") == STOPS[0] and _starts_empty(feature):
                yield (
                    f"{here} isn't in the app at {STOPS[0]}, so it needs nothing "
                    f"there. Say from which size it needs {there}."
                )
            elif is_missing(
                part_of(need, "from"),
                picks[here],
                part_of(need, "at_least"),
                picks[there],
            ):
                yield (
                    f"Your picks don't fit: {here} at {picks[here]} needs more of "
                    f"{there}."
                )


def _starts_empty(feature: Any) -> bool:
    """Say whether the smallest size of a feature means that it isn't there."""
    sizes = part_of(feature, "sizes")
    return isinstance(sizes, list) and not (sizes and part_of(sizes[0], "adds"))


def is_missing(since: Any, size: Any, at_least: Any, other: Any) -> bool:
    """Say whether a feature of this size is without something it needs."""
    if not all(each in STOPS for each in (since, size, at_least, other)):
        return False
    is_big_enough = STOPS.index(size) >= STOPS.index(since)
    return is_big_enough and STOPS.index(other) < STOPS.index(at_least)
