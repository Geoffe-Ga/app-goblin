"""Count the colors in a PNG picture, with nothing but Python.

It reads what logos are saved as: 8 bits a channel, not interlaced. Anything
else is refused with what to do about it. A picture comes from outside, so its
size is known before any of it is unpacked.
"""

import struct
import zlib
from collections import Counter
from collections.abc import Iterator

START = b"\x89PNG\r\n\x1a\n"
GRAY, RGB, PALETTE, GRAY_ALPHA, RGB_ALPHA = 0, 2, 3, 4, 6
CHANNELS = {GRAY: 1, RGB: 3, PALETTE: 1, GRAY_ALPHA: 2, RGB_ALPHA: 4}
# The slowest kind of picture takes about two seconds for each million.
MOST_PIXELS = 2_000_000
SEEN = 128
DAMAGED = "The picture is damaged or cut off. Ask for it again."
TOO_BIG = f"The picture has more than {MOST_PIXELS:,} pixels. Ask for a smaller one."
OTHER_KIND = (
    "This kind of PNG can't be read here. Save it again as a plain one, "
    "with 8 bits a channel and not interlaced."
)

Color = tuple[int, int, int]


class PictureError(Exception):
    """The picture can't be read. The message says why."""


def count_colors(held: bytes) -> Counter[Color]:
    """Return how many pixels each color has. See-through ones don't count.

    Raises:
        PictureError: The picture is damaged, too big or saved another way.
    """
    try:
        return _count(held)
    except (struct.error, zlib.error, IndexError, ValueError, KeyError) as error:
        raise PictureError(DAMAGED) from error


def _count(held: bytes) -> Counter[Color]:
    """Read the parts, then the pixels."""
    parts: dict[bytes, bytes] = {}
    for name, body in _parts(held):
        parts[name] = parts.get(name, b"") + body
    width, height, kind = _read_head(parts[b"IHDR"])
    step = CHANNELS[kind]
    size = (width * step + 1) * height
    raw = zlib.decompressobj().decompress(parts[b"IDAT"], size)
    if len(raw) != size:
        raise PictureError(DAMAGED)
    pixels: Counter[bytes] = Counter()
    for row in _rows(raw, width * step, step):
        pixels.update(row[at : at + step] for at in range(0, len(row), step))
    found: Counter[Color] = Counter()
    for pixel, count in pixels.items():
        color = _color(pixel, kind, parts)
        if color:
            found[color] += count
    return found


def _read_head(head: bytes) -> tuple[int, int, int]:
    """Return the width, the height and the kind of a picture this can read."""
    width, height, depth, kind, _, _, interlaced = struct.unpack(">IIBBBBB", head)
    if depth != 8 or interlaced or kind not in CHANNELS:
        raise PictureError(OTHER_KIND)
    # Without a pixel there's no size to hold the unpacking to.
    if not width * height:
        raise PictureError(DAMAGED)
    if width * height > MOST_PIXELS:
        raise PictureError(TOO_BIG)
    return width, height, kind


def _parts(held: bytes) -> Iterator[tuple[bytes, bytes]]:
    """Return the name and the body of each part of the file."""
    at = len(START)
    while at < len(held):
        (length,) = struct.unpack_from(">I", held, at)
        yield held[at + 4 : at + 8], held[at + 8 : at + 8 + length]
        at += length + 12


def _rows(raw: bytes, width: int, step: int) -> Iterator[bytes]:
    """Undo the filter on each row, which builds on the row above."""
    above = bytearray(width)
    for at in range(0, len(raw), width + 1):
        row = bytearray(raw[at + 1 : at + 1 + width])
        _unfilter(raw[at], row, above, step)
        yield bytes(row)
        above = row


def _unfilter(how: int, row: bytearray, above: bytearray, step: int) -> None:
    """Add what the filter took away from each byte of a row."""
    if how not in range(5):
        raise ValueError(how)
    for at in range(len(row)) if how else ():
        left = row[at - step] if at >= step else 0
        corner = above[at - step] if at >= step else 0
        guess = (0, left, above[at], (left + above[at]) // 2)
        added = guess[how] if how < 4 else _nearest(left, above[at], corner)
        row[at] = (row[at] + added) & 0xFF


def _nearest(left: int, up: int, corner: int) -> int:
    """Return the neighbor closest to left + up - corner, as the format says."""
    guess = left + up - corner
    return min((left, up, corner), key=lambda value: abs(guess - value))


def _color(pixel: bytes, kind: int, parts: dict[bytes, bytes]) -> Color | None:
    """Return a pixel's color, or nothing for one that's mostly see-through."""
    shown = 255
    if kind == PALETTE:
        place = pixel[0]
        clear = parts.get(b"tRNS", b"")
        shown = clear[place] if place < len(clear) else 255
        pixel = parts[b"PLTE"][place * 3 : place * 3 + 3]
    elif kind in {GRAY_ALPHA, RGB_ALPHA}:
        pixel, shown = pixel[:-1], pixel[-1]
    if shown < SEEN:
        return None
    red, green, blue = pixel if len(pixel) == 3 else pixel * 3
    return red, green, blue
