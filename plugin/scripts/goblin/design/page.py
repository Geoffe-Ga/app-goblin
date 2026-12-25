"""Read what a design page says about its samples.

The page keeps every color and size as data, under the id "looks", and draws
its samples from that:

    {"looks": [{"when": {}, "colors": {"ink": "#222222"}, "sizes": {"button": 44}},
               {"when": {"theme": "dark"}, "colors": {"ink": "#eeeeee"}}],
     "text": [["ink", "paper"]], "shapes": [["line", "paper"]],
     "controls": {"btn": "button"}}

A look holds when every option in its "when" is picked, and a later look wins.
"text" and "shapes" pair a color with the one behind it. "controls" says which
size each class of button uses. The styles for the samples have the id "samples".
"""

import json
import math
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

LOOKS, SAMPLES = "looks", "samples"
TEXT, SHAPES = "text", "shapes"
# What Apple asks for a finger, in pixels. WCAG 2.2 AA settles for 24.
SMALLEST = 44
HEX = re.compile(r"#[0-9a-f]{6}", re.IGNORECASE)
COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)

Pair = tuple[str, str]


class PageError(Exception):
    """The page can't be checked. The message says what it lacks."""


@dataclass(frozen=True)
class Look:
    """Values that hold when these options are picked."""

    when: dict[str, str]
    colors: dict[str, str]
    sizes: dict[str, float]


@dataclass(frozen=True)
class Page:
    """A design page: its data, the styles of its samples and its full source."""

    looks: tuple[Look, ...]
    pairs: dict[str, tuple[Pair, ...]]
    controls: dict[str, str]
    styles: str
    markup: str


class _Blocks(HTMLParser):
    """Collect the text of every style and script that has an id."""

    def __init__(self) -> None:
        super().__init__()
        self.held: dict[str, str] = {}
        self._inside: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Start a block. A second one with the same id adds to the first."""
        name = dict(attrs).get("id")
        self._inside = name if tag in {"style", "script"} else None

    def handle_endtag(self, tag: str) -> None:
        """End the block."""
        self._inside = None

    def handle_data(self, data: str) -> None:
        """Keep the text of a block that has an id."""
        if self._inside:
            self.held[self._inside] = self.held.get(self._inside, "") + data


def read_page(markup: str) -> Page:
    """Read a page's data and its sample styles.

    Raises:
        PageError: A block is missing or damaged.
    """
    blocks = _Blocks()
    blocks.feed(markup)
    for name in (LOOKS, SAMPLES):
        if not blocks.held.get(name, "").strip():
            raise PageError(f'The page has no "{name}" block, so nothing was checked.')
    try:
        page = _read_looks(json.loads(blocks.held[LOOKS]), blocks.held[SAMPLES], markup)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
        raise PageError(f'The "{LOOKS}" block is damaged: {error!r}') from error
    if not (page.pairs[TEXT] and page.controls):
        raise PageError(f'The "{LOOKS}" block names no {TEXT} pairs or no controls.')
    return page


def _read_looks(held: Any, styles: str, markup: str) -> Page:
    """Turn the data into something with a fixed shape."""
    return Page(
        looks=tuple(
            Look(
                when=_words(look.get("when", {})),
                colors={name: _hex(it) for name, it in look.get("colors", {}).items()},
                sizes={name: _size(it) for name, it in look.get("sizes", {}).items()},
            )
            for look in held["looks"]
        ),
        pairs={
            kind: tuple((_word(front), _word(back)) for front, back in held[kind])
            for kind in (TEXT, SHAPES)
        },
        controls=_words(held["controls"]),
        styles=COMMENT.sub("", styles),
        markup=markup,
    )


def _word(value: Any) -> str:
    """Return a name, and refuse a list or a number in its place."""
    if not isinstance(value, str):
        raise TypeError(f"{value!r} isn't a name")
    return value


def _words(held: Any) -> dict[str, str]:
    """Return names that lead to names."""
    return {name: _word(value) for name, value in held.items()}


def _size(value: Any) -> float:
    """Return a size in pixels. "Not a number" would pass every comparison."""
    size = float(value)
    if not math.isfinite(size):
        raise ValueError(f"{value!r} isn't a size")
    return size


def _hex(value: Any) -> str:
    """Return a color written out in full, the only form this can measure."""
    if not HEX.fullmatch(value):
        raise ValueError(f"{value!r} isn't a color like #1a2b3c")
    return str(value)
