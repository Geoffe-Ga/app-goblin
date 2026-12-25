"""Size an app that's already there, starting from what it does today.

Whoever read the code says which size each feature has now, and in which files it
shows. The files are looked up again, so a size can't rest on a memory or a guess.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.spec.stops import STOPS
from goblin.spec.words import check_lines, check_parts, part_of

LINE_NUMBER = re.compile(r":\d+$")


@dataclass(frozen=True)
class Today:
    """The size that a feature has in the app now, and the files that show it."""

    size: str
    seen_in: tuple[str, ...]


def build_today(held: dict[str, Any] | None) -> Today | None:
    """Turn data that was checked into what's in the app now, if anything is."""
    return Today(held["size"], tuple(held["seen_in"])) if held else None


def check_today(held: Any, where: str) -> Iterator[str]:
    """Say what's wrong with one feature's size in the app now."""
    if held is None:
        return
    spot = f"{where}, today"
    yield from check_parts(held, spot, others=("size", "seen_in"))
    if part_of(held, "size") not in STOPS:
        yield f'{spot} needs a "size": {", ".join(STOPS)}.'
    seen_in = part_of(held, "seen_in", [])
    yield from check_lines(seen_in, "seen_in", spot)
    if not seen_in:
        yield f'{spot} needs "seen_in", the files that show it.'


def check_smallest(features: list[Any]) -> Iterator[str]:
    """Say where a feature's smallest size doesn't fit an app that's there.

    That size is nothing for a feature the app hasn't got, and something for one that
    the app has at that size.
    """
    if not any(part_of(each, "today") for each in features):
        return
    for feature in features:
        sizes = part_of(feature, "sizes")
        if not isinstance(sizes, list) or not sizes:
            continue
        today, adds = part_of(feature, "today"), part_of(sizes[0], "adds")
        if adds and not today:
            yield (
                f"{part_of(feature, 'id')} isn't in the app today, so its {STOPS[0]} "
                'has to be nothing: an empty "adds".'
            )
        if not adds and part_of(today, "size") == STOPS[0]:
            yield (
                f"{part_of(feature, 'id')} is in the app today at {STOPS[0]}, and that "
                'holds nothing. Say what it holds, or leave out "today".'
            )


def find_unseen(code: Path, places: dict[str, Today | None]) -> list[str]:
    """Name each file that should show a feature and isn't in the app's code.

    The places go by the feature's name. A line number at the end is fine.
    """
    top = code.resolve()
    unseen = []
    for name, today in places.items():
        for place in today.seen_in if today else ():
            path = (top / LINE_NUMBER.sub("", place)).resolve()
            if not (path.is_relative_to(top) and path.is_file()):
                unseen.append(f"{name}: {place}")
    return unseen
