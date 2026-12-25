"""Check a picture before an app uses it: how heavy it is, and words on top of it.

A picture that's too heavy keeps people on a phone waiting, so it's refused with a
smaller size to save it at. Words over a picture have to be readable on all of it.
What can't be measured is a problem too, because nobody would hear about it later.
"""

import re
import struct
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

from goblin.design.brand import COLOR, PLAIN, read_color
from goblin.design.checks import NEEDED, contrast
from goblin.design.page import TEXT
from goblin.design.partners import write_color
from goblin.design.png import START as PNG
from goblin.design.png import PictureError, count_colors

MOST_BYTES = 400_000
# Enough for the whole width of a laptop, or for half of it on a sharp screen.
LONGEST = 1600
# A few pixels along an edge don't keep anyone from reading.
MOST_FAILING = 0.01

DARK_PART = re.compile(
    r"@media[^{]*prefers-color-scheme:\s*dark[^{]*\{((?:[^{}]*\{[^{}]*\})*[^{}]*)\}"
)
SVG = re.compile(
    rb"\s*(?:<\?xml[^>]*>\s*|<!--.*?-->\s*|<!DOCTYPE[^>]*>\s*)*<svg\b", re.DOTALL
)
SHAPE = re.compile(r"<(?:path|rect|circle|ellipse|polygon|polyline|text)\b[^>]*>")
PAINTED = re.compile(r"\b(?:fill|class|style)\s*=")
PAINTS_ALL = re.compile(r"<(?:svg|g)\b[^>]*\bfill\s*=")
# A color that's a word, like fill="red" or fill: red.
NAMED = re.compile(
    r"\b(?:fill|stroke|stop-color|color)\s*[:=]\s*[\"']?([a-zA-Z]+)\b(?!\()"
)
NO_COLOR = {"none", "transparent", "inherit"}
# With one of these, the colors in the file aren't the ones that people see.
UNCLEAR = re.compile(r"<image\b|<foreignObject\b|opacity|<filter\b|mix-blend-mode")

TOO_HEAVY = "{} is {:.1f} MB, and people on a phone would wait for it. {}"
SMALLER = "Save it at {:,} by {:,} pixels, as WebP, and under {} KB."
SAME_SIZE = "Its {:,} by {:,} pixels are fine. Save it as WebP, and under {} KB."
ANY_SIZE = "Save it as WebP, at most {:,} pixels wide and under {} KB."
MOVE_WORDS = "Put the words beside the picture, or on a panel of one color."
HARD_TO_READ = "{}: {} words on {} are {} to 1{}, and they need {}. " + MOVE_WORDS
NO_TELLING = "{}: nobody can tell whether words on it can be read, because {}. "
NO_DARK_WORDS = (
    "{} changes in the dark. Say which color the words have there, with "
    "--words-in-dark."
)

Size = tuple[int, int]


class NotAPictureError(Exception):
    """The file isn't a picture that a browser shows."""


def check_picture(
    path: Path, words: str | None = None, in_dark: str | None = None
) -> Iterator[str]:
    """Name what's wrong with a picture.

    Args:
        path: The picture.
        words: The color of words on top of it. Leave it out if there are none.
        in_dark: The color of those words on a phone in dark mode, if it differs.

    Raises:
        NotAPictureError: The file is something else.
        OSError: The file can't be read.
    """
    held = path.read_bytes()
    find_size = _find_reader(held)
    if len(held) > MOST_BYTES:
        advice = _suggest(find_size(held))
        yield TOO_HEAVY.format(path.name, len(held) / 1_000_000, advice)
    if words and SVG.match(held):
        yield from _check_words_on_svg(path.name, held.decode(), words, in_dark)
    elif words:
        yield from _check_words_on_pixels(path.name, held, words)


def is_picture(path: Path) -> bool:
    """Say whether a file is a picture, by what's in it and not by its name."""
    try:
        _find_reader(path.read_bytes())
    except NotAPictureError:
        return False
    return True


def _find_reader(held: bytes) -> Callable[[bytes], Size | None]:
    """Return what reads the size of this kind of picture."""
    readers: tuple[tuple[bool, Callable[[bytes], Size | None]], ...] = (
        (held.startswith(PNG), _read_png),
        (held.startswith(b"\xff\xd8\xff"), _read_jpeg),
        (held[:4] == b"RIFF" and held[8:12] == b"WEBP", _read_nothing),
        (held.startswith((b"GIF87a", b"GIF89a")), _read_gif),
        (held[4:12] in {b"ftypavif", b"ftypavis"}, _read_nothing),
        (bool(SVG.match(held)), _read_nothing),
    )
    for fits, reader in readers:
        if fits:
            return reader
    raise NotAPictureError


def _suggest(size: Size | None) -> str:
    """Say how to save a picture so that it's light enough."""
    most = MOST_BYTES // 1000
    if not size or not min(size):
        return ANY_SIZE.format(LONGEST, most)
    if max(size) <= LONGEST:
        return SAME_SIZE.format(*size, most)
    wide, high = (max(1, side * LONGEST // max(size)) for side in size)
    return SMALLER.format(wide, high, most)


def _read_nothing(held: bytes) -> None:
    """Leave the size open."""
    del held


def _read_png(held: bytes) -> Size | None:
    """Read the size from the first part of a PNG."""
    return _unpack(">II", held, 16)


def _read_gif(held: bytes) -> Size | None:
    """Read the size from the top of a GIF."""
    return _unpack("<HH", held, 6)


def _read_jpeg(held: bytes) -> Size | None:
    """Go from part to part of a JPEG, up to the one that has the size."""
    at = 2
    while head := _unpack(">HH", held, at):
        name, length = head
        # These start a picture. The others in this range hold tables.
        if 0xFFC0 <= name <= 0xFFCF and name not in {0xFFC4, 0xFFC8, 0xFFCC}:
            size = _unpack(">HH", held, at + 5)
            return size and (size[1], size[0])
        at += 2 + max(length, 2)
    return None


def _unpack(form: str, held: bytes, at: int) -> Size | None:
    """Read two numbers, unless the file ends before them."""
    if len(held) < at + struct.calcsize(form):
        return None
    first, second = struct.unpack_from(form, held, at)
    return first, second


def _check_words_on_svg(
    name: str, text: str, words: str, in_dark: str | None
) -> Iterator[str]:
    """Hold the words against every color of a drawing, in light and in dark."""
    if UNCLEAR.search(text):
        yield NO_TELLING.format(name, "its colors mix") + MOVE_WORDS
        return
    dark = "".join(DARK_PART.findall(text))
    light = DARK_PART.sub("", text)
    if dark and not in_dark:
        yield NO_DARK_WORDS.format(name)
    for part, color, when in ((light, words, ""), (dark, in_dark, " in the dark")):
        if part and color:
            yield from _hold_against(name, _find_colors(part), color, when)


def _find_colors(text: str) -> list[str | None]:
    """Return each color that a drawing names, or None for one that can't be read."""
    found = [read_color(color.lower()) for color in COLOR.findall(text)]
    named = {word.lower() for word in NAMED.findall(text)} - NO_COLOR
    found += [PLAIN.get(word) for word in sorted(named)]
    # A shape without a color is black.
    bare = [shape for shape in SHAPE.findall(text) if not PAINTED.search(shape)]
    if bare and not PAINTS_ALL.search(text):
        found.append(PLAIN["black"])
    return found


def _hold_against(
    name: str, colors: Sequence[str | None], words: str, when: str
) -> Iterator[str]:
    """Name the color that these words are the hardest to read on."""
    known = {color for color in colors if color}
    if not known or None in colors:
        yield NO_TELLING.format(name, "it has a color I can't read") + MOVE_WORDS
        return
    worst = min(sorted(known), key=lambda color: contrast(words, color))
    if (found := contrast(words, worst)) < NEEDED[TEXT]:
        yield _say_hard(name, words, worst, when, found)


def _check_words_on_pixels(name: str, held: bytes, words: str) -> Iterator[str]:
    """Hold the words against every pixel. Only a PNG can be opened here."""
    if not held.startswith(PNG):
        reason = "only PNG and SVG pictures can be measured"
        yield NO_TELLING.format(name, reason) + MOVE_WORDS
        return
    try:
        counted = count_colors(held)
    except PictureError as error:
        yield f"{name}: {error}"
        return
    colors = {
        write_color(*(share / 255 for share in color)): count
        for color, count in counted.items()
    }
    failing = {it for it in colors if contrast(words, it) < NEEDED[TEXT]}
    if sum(colors[it] for it in failing) > MOST_FAILING * counted.total():
        # The one that takes the most room says more than one odd pixel.
        worst = max(sorted(failing), key=lambda color: colors[color])
        yield _say_hard(name, words, worst, "", contrast(words, worst))


def _say_hard(name: str, words: str, back: str, when: str, found: float) -> str:
    """Say which words can't be read on which color."""
    shown = int(found * 100) / 100
    return HARD_TO_READ.format(name, words, back, shown, when, NEEDED[TEXT])
