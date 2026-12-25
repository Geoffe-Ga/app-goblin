"""Write small PNG pictures, so that no picture has to be kept in the repo."""

import struct
import zlib
from collections.abc import Sequence
from itertools import chain

FILTERS = 5


def make_png(
    rows: Sequence[Sequence[tuple[int, ...]]],
    kind: int,
    how: int = 0,
    *,
    depth: int = 8,
    interlaced: int = 0,
    extra: tuple[tuple[bytes, bytes], ...] = (),
) -> bytes:
    """Return a picture, with every row saved through the same filter."""
    head = struct.pack(
        ">IIBBBBB", len(rows[0]), len(rows), depth, kind, 0, 0, interlaced
    )
    step = len(rows[0][0])
    above = bytes(len(rows[0]) * step)
    raw = b""
    for row in rows:
        line = bytes(chain.from_iterable(row))
        raw += bytes([how]) + _filter(how, line, above, step)
        above = line
    parts = ((b"IHDR", head), *extra, (b"IDAT", zlib.compress(raw)), (b"IEND", b""))
    return b"\x89PNG\r\n\x1a\n" + b"".join(_part(*part) for part in parts)


def _part(name: bytes, body: bytes) -> bytes:
    """Return one part, with its length and its sum."""
    end = struct.pack(">I", zlib.crc32(name + body))
    return struct.pack(">I", len(body)) + name + body + end


def _filter(how: int, line: bytes, above: bytes, step: int) -> bytes:
    """Take away what the format says each filter takes away."""
    left = bytes(step) + line[: len(line) - step]
    corner = bytes(step) + above[: len(above) - step]
    taken = []
    for a, b, c in zip(left, above, corner, strict=True):
        near = a + b - c
        _, place = min((abs(near - v), place) for place, v in enumerate((a, b, c)))
        taken.append((0, a, b, (a + b) // 2, (a, b, c)[place]))
    return bytes((v - t[how]) & 0xFF for v, t in zip(line, taken, strict=True))
