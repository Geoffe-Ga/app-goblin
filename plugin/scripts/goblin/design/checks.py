"""Check that every sample on a design page can be read and pressed.

A page draws its samples from its own data, so this measures the values that the
person will see, in every mix of options. styles.py finds what would be shown
without coming from that data.
"""

import math
from collections.abc import Iterable, Iterator
from itertools import product
from typing import TypeVar

from goblin.design.page import SHAPES, SMALLEST, TEXT, Look, Page, PageError
from goblin.design.styles import check_styles

# WCAG 2.2 AA asks this much between words, or a shape that means something, and
# what's behind them.
NEEDED = {TEXT: 4.5, SHAPES: 3.0}
# Every mix of five questions with five options each fits. It takes a moment.
MOST_MIXES = 10_000
Value = TypeVar("Value")


def find_problems(page: Page) -> list[str]:
    """Name everything to fix or leave out before the person sees the page."""
    found = [*_check_contrast(page), *_check_sizes(page), *check_styles(page)]
    return [*dict.fromkeys(found)]


def contrast(front: str, back: str) -> float:
    """Return how far apart two colors are, from 1 to 21, as WCAG defines it."""
    low, high = sorted((_light(front), _light(back)))
    return (high + 0.05) / (low + 0.05)


def _light(color: str) -> float:
    """Return a color's relative luminance."""
    red, green, blue = (_channel(int(color[at : at + 2], 16)) for at in (1, 3, 5))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _channel(value: int) -> float:
    """Undo the curve that screens put on one channel."""
    share = value / 255
    if share <= 0.04045:
        return share / 12.92
    return float(((share + 0.055) / 1.055) ** 2.4)


def _check_contrast(page: Page) -> Iterator[str]:
    """Measure each pair in every mix of the options that change it."""
    for kind, needed in NEEDED.items():
        for front, back in page.pairs[kind]:
            looks = [look for look in page.looks if {front, back} & {*look.colors}]
            for picked in _mixes(looks):
                held = _merge(look.colors for look in looks if _holds(look, picked))
                if not {front, back} <= {*held}:
                    yield f"{front} on {back}: one has no color{_told(picked)}."
                elif (found := contrast(held[front], held[back])) < needed:
                    yield (
                        f"{front} on {back} is {int(found * 100) / 100} to 1"
                        f"{_told(picked)}. For {kind}, it needs {needed}."
                    )


def _check_sizes(page: Page) -> Iterator[str]:
    """Measure each kind of control in every mix of the options that change it."""
    for name in sorted({*page.controls.values()}):
        looks = [look for look in page.looks if name in look.sizes]
        for picked in _mixes(looks):
            held = _merge(look.sizes for look in looks if _holds(look, picked))
            if name not in held:
                yield f"{name}: it has no size{_told(picked)}."
            elif held[name] < SMALLEST:
                yield (
                    f"{name} is {held[name]:g} pixels high{_told(picked)}. "
                    f"A finger needs {SMALLEST}."
                )


def _mixes(looks: list[Look]) -> Iterator[dict[str, str]]:
    """Return every mix of the options these looks ask about.

    Each question also has an answer that no look names, like today's look.

    Raises:
        PageError: There are too many to try, so nothing can be said.
    """
    options: dict[str, dict[str | None, None]] = {}
    for look in looks:
        for question, option in look.when.items():
            options.setdefault(question, {None: None})[option] = None
    count = math.prod(map(len, options.values()))
    if count > MOST_MIXES:
        raise PageError(
            f"{', '.join(options)} change the same color or size, in {count:,} mixes. "
            f"That's too many to check. Get below {MOST_MIXES:,}."
        )
    for picked in product(*options.values()):
        mix = zip(options, picked, strict=True)
        yield {question: option for question, option in mix if option is not None}


def _holds(look: Look, picked: dict[str, str]) -> bool:
    """Say whether a look applies to these picks."""
    return look.when.items() <= picked.items()


def _merge(held: Iterable[dict[str, Value]]) -> dict[str, Value]:
    """Put looks on top of each other. A later one wins."""
    return {name: value for each in held for name, value in each.items()}


def _told(picked: dict[str, str]) -> str:
    """Say which picks bring a problem up."""
    if not picked:
        return ""
    return " with " + ", ".join(f"{name}={option}" for name, option in picked.items())
