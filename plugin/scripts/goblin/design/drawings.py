"""Draw an app's own pictures in the colors of its kit.

There are three kinds: icons, pictures for a screen with nothing on it, and one
drawing for the top of a page. plugin/design/artwork holds the first two as plain
shapes that were drawn for App Goblin, with words for people who can't see them.
The header is worked out from the app's name, so each app gets its own.

An icon takes its color from the words around it. The others hold the kit's
colors in light and in dark, because a picture can't read the app's tokens.
"""

import json
from collections.abc import Iterable, Iterator
from hashlib import sha256
from html import escape
from itertools import pairwise
from pathlib import Path
from typing import Any, NamedTuple

from goblin.design.kit import DARK, LIGHT, Kit

ARTWORK = Path(__file__).resolve().parents[3] / "design" / "artwork"
ICONS, HEADER = "icons.svg", "header.svg"
MADE = (
    "<!-- Made from docs/goblin/kit.json. Change that file, then draw this again. -->"
)
NO_NAME = "The app needs a name."
HEADER_TEXT = "Hills with the sun behind them"
WIDE, HIGH = 1200, 320
STEP = 200
# How high each row of hills starts, from the back to the front.
HILLS = (("brand-soft", 150), ("panel", 205), ("brand", 260))
# From this corner on, a brand is a round one.
ROUND = 6
ICON_USE = (
    '<svg width="24" height="24" role="img" aria-label="{}"><use href="{}#{}"/></svg>'
)
PICTURE_USE = '<img src="{}" width="{}" height="{}" alt="{}">'

Point = tuple[int, int]


class ArtworkError(Exception):
    """The pictures can't be drawn. The message says why."""


class Layer(NamedTuple):
    """One shape of a picture. It's filled with a color of the kit, or drawn in it."""

    how: str
    color: str
    path: str


class Drawing(NamedTuple):
    """A picture's file, what it shows and how a page uses it."""

    file: str
    markup: str
    use: str


def draw_all(kit: Kit, app: str) -> list[Drawing]:
    """Return every picture for one app.

    Raises:
        ArtworkError: The app has no name.
    """
    name = " ".join(app.split())
    if not name:
        raise ArtworkError(NO_NAME)
    return [_draw_icons(kit), *_draw_pictures(kit), _draw_header(kit, name)]


def write_all(drawings: Iterable[Drawing], folder: Path) -> list[Path]:
    """Write the pictures, over older ones of our own only.

    Raises:
        ArtworkError: The folder is missing, or a file there is someone else's.
        OSError: A file can't be read or written.
    """
    if not folder.is_dir():
        raise ArtworkError(f"{folder} isn't there. Check the path, or make it first.")
    texts = {folder / drawing.file: drawing.markup for drawing in drawings}
    for path in texts:
        if path.exists() and not path.read_bytes().startswith(MADE.encode()):
            raise ArtworkError(
                f"{path} isn't one of these pictures. Pick another folder."
            )
    for path, text in texts.items():
        path.write_text(text, encoding="utf-8")
    return [*texts]


def _read(name: str) -> dict[str, Any]:
    """Return the shapes that one file holds."""
    held: dict[str, Any] = json.loads((ARTWORK / name).read_text(encoding="utf-8"))
    return held


def _draw_icons(kit: Kit) -> Drawing:
    """Put every icon in one file, so that a page loads them once."""
    icons = _read("icons.json")
    ends = _line_ends(kit)
    symbols = [
        f'<symbol id="{name}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="2" {ends}><title>{escape(icon["text"])}</title>'
        f'<path d="{icon["path"]}"/></symbol>'
        for name, icon in icons.items()
    ]
    lines = (MADE, '<svg xmlns="http://www.w3.org/2000/svg">', *symbols, "</svg>", "")
    name, icon = next(iter(icons.items()))
    use = f"{ICON_USE.format(escape(icon['text']), ICONS, name)}\nIcons: "
    return Drawing(ICONS, "\n".join(lines), use + ", ".join(icons))


def _draw_pictures(kit: Kit) -> Iterator[Drawing]:
    """Draw each picture for a screen with nothing on it."""
    for name, held in _read("pictures.json").items():
        layers = [
            Layer(how, layer[how], layer["path"])
            for layer in held["layers"]
            for how in ("fill", "line")
            if how in layer
        ]
        file = f"{name}.svg"
        yield Drawing(
            file,
            _write_picture(kit, (240, 180), held["text"], layers),
            PICTURE_USE.format(file, 240, 180, escape(held["text"])),
        )


def _draw_header(kit: Kit, app: str) -> Drawing:
    """Draw hills that only this app's name gives."""
    picks = sha256(app.casefold().encode()).digest()
    sun, size = 150 + picks[0] * 900 // 255, 44 + picks[1] % 37
    layers = [
        Layer("fill", "wash", f"M0 0H{WIDE}V{HIGH}H0z"),
        Layer(
            "fill",
            "accent",
            f"M{sun - size} 165a{size} {size} 0 1 0 {size * 2} 0"
            f"a{size} {size} 0 1 0-{size * 2} 0z",
        ),
    ]
    for row, (color, base) in enumerate(HILLS, 1):
        tops = [
            (at * STEP, base + picks[row * 8 + at] * 56 // 255 - 28)
            for at in range(WIDE // STEP + 1)
        ]
        layers.append(Layer("fill", color, _join(tops, kit)))
    return Drawing(
        HEADER,
        _write_picture(kit, (WIDE, HIGH), HEADER_TEXT, layers),
        # It only decorates, so a screen reader should pass it by.
        PICTURE_USE.format(HEADER, WIDE, HIGH, ""),
    )


def _join(tops: list[Point], kit: Kit) -> str:
    """Return the outline of one row of hills, as round or as sharp as the brand."""
    (_, start), *inner, last = tops
    if _is_round(kit):
        # Each top pulls the line toward it, up to halfway to the next one.
        ends = [
            ((x + next_x) // 2, (y + next_y) // 2)
            for (x, y), (next_x, next_y) in pairwise(inner)
        ]
        line = "".join(
            f"Q{x} {y} {to_x} {to_y}"
            for (x, y), (to_x, to_y) in zip(inner, [*ends, last], strict=True)
        )
    else:
        line = "".join(f"L{x} {y}" for x, y in (*inner, last))
    return f"M0 {HIGH}V{start}{line}V{HIGH}z"


def _write_picture(
    kit: Kit, size: tuple[int, int], text: str, layers: list[Layer]
) -> str:
    """Return one picture that follows the light or the dark of the phone."""
    used = dict.fromkeys((layer.how, layer.color) for layer in layers)
    light, dark = (
        " ".join(_style(how, color, kit.colors[theme][color]) for how, color in used)
        for theme in (LIGHT, DARK)
    )
    shapes = [
        f'<path class="{how}-{color}" d="{path}"/>' for how, color, path in layers
    ]
    wide, high = size
    return "\n".join(
        (
            MADE,
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide} {high}" '
            f'width="{wide}" height="{high}" role="img" fill="none" stroke-width="4" '
            f"{_line_ends(kit)}>",
            f"<title>{escape(text)}</title>",
            f"<style>{light}",
            f"@media (prefers-color-scheme: dark) {{{dark}}}</style>",
            *shapes,
            "</svg>",
            "",
        )
    )


def _style(how: str, color: str, value: str) -> str:
    """Return the rule that gives a shape its color."""
    return f".{how}-{color}{{{'fill' if how == 'fill' else 'stroke'}:{value}}}"


def _is_round(kit: Kit) -> bool:
    """Say whether the brand's own buttons have round corners."""
    return kit.buttons["corner"] >= ROUND


def _line_ends(kit: Kit) -> str:
    """Return how a line ends and turns, like the brand's buttons do."""
    cap, join = ("round", "round") if _is_round(kit) else ("square", "miter")
    return f'stroke-linecap="{cap}" stroke-linejoin="{join}"'
