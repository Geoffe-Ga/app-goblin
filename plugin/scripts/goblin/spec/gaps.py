"""Keep what the three attacks on a draft found and nobody fixed.

An attack that found nothing leaves an empty list. One that never ran leaves
none, so the two can't be mixed up.
"""

from collections.abc import Iterator
from typing import Any

from goblin.spec.words import check_lines, check_parts, one_line

# The three sides, and what to call each one.
SIDES = {
    "facts": "missing facts",
    "security": "security",
    "newcomer": "what trips up a newcomer",
}

Gaps = dict[str, tuple[str, ...]]


def build_gaps(held: dict[str, list[str]]) -> Gaps:
    """Turn data that was checked into the open findings of each side."""
    return {side: tuple(map(one_line, held[side])) for side in SIDES if side in held}


def check_gaps(gaps: Any) -> Iterator[str]:
    """Say what's wrong with the list of findings."""
    yield from check_parts(gaps, "Gaps", others=tuple(SIDES))
    if isinstance(gaps, dict):
        for side in SIDES:
            yield from check_lines(gaps.get(side, []), side, "Gaps")


def not_attacked(gaps: Gaps) -> list[str]:
    """Name the sides that no attack came from."""
    return [name for side, name in SIDES.items() if side not in gaps]
