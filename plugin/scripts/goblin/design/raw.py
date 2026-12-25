"""Find colors that are written out where a token from the kit belongs.

A reskin works when one change in the kit reaches everything. A color that's
written out stays behind. So this reads what a pull request adds to the files
that hold the look, and what a reskin issue asks for, and names the token to use.

A picture has its own colors, and so do the kit and the picks in docs/goblin.
The tokens' own style sheet is made from the kit, so it's left out too.
"""

import math
import re
from collections.abc import Iterable, Iterator
from itertools import groupby
from operator import itemgetter
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from goblin.design.brand import PLAIN, read_color
from goblin.design.kit import COLORS, LIGHT, MADE, Kit
from goblin.design.styles import WORDS
from goblin.safety.secrets import HUNK, git, read_hunk, read_name
from goblin.state.look import PLANNING_FOLDER

LOOKS = {
    *(".css", ".scss", ".sass", ".less", ".html", ".htm", ".jinja", ".j2", ".njk"),
    *(".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".vue", ".svelte", ".astro"),
    *(".py", ".php", ".rb", ".erb", ".swift", ".kt", ".dart", ".json", ".webmanifest"),
}
PAINT = (
    r"(?:--[\w-]+|"
    r"[\w-]*(?:color|background|fill|stroke|border|outline|shadow)[\w-]*)"
)
# "color: red", fill="red" and "color": "red", up to the end of what's set.
SET = re.compile(
    rf"(?<![\w-]){PAINT}[\"']?\s*[:=]\s*[\"']?([^;\"'{{}}]+)", re.IGNORECASE
)
NAMED = re.compile(
    rf"(?<![\w#.-])(?:{'|'.join(WORDS.split())})(?![\w(.-])", re.IGNORECASE
)
SHORT = re.compile(r"(?<![\w&])#[0-9a-f]{3,4}(?![\w-])", re.IGNORECASE)
# These can't be anything but a color, wherever they stand.
SURE = re.compile(
    r"(?<!url\()(?<!href=[\"'])(?<![\w&/])#(?:[0-9a-f]{8}|[0-9a-f]{6})(?![\w-])"
    r"|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(\s*[-.\d][^()]*\)",
    re.IGNORECASE,
)
# A browser reads these before any style sheet, so no token can reach them.
NO_TOKENS = re.compile(r"theme[-_]color|background_color")
SEE_THROUGH = (
    "For a see-through color, mix one of the kit's: "
    "color-mix(in srgb, var(--color-ink) 20%, transparent)."
)
READABLE = ("#", "rgb", "hsl")
NOTHING_NEW = "{} holds no change that isn't in {} already, so nothing was checked."


class RawError(Exception):
    """There's nothing to check. The message says why."""


class Raw(NamedTuple):
    """A color that's written out, and where."""

    place: str
    color: str


def read_change(folder: Path, base: str) -> Iterator[Raw]:
    """Return each color that this branch writes out and the base doesn't.

    Raises:
        RawError: The branch changes nothing.
        GitError: Git can't compare the two.
    """
    # The same settings for everyone, as in secrets.py.
    raw = git(
        folder,
        *("-c", "core.quotePath=false", "diff", "--unified=0", "--no-renames"),
        *("--no-color", "--no-ext-diff", "--no-textconv", "--no-relative"),
        *("--inter-hunk-context=0", "--src-prefix=a/", "--dst-prefix=b/"),
        *("--end-of-options", f"{base}...HEAD", "--"),
    )
    if not raw.strip():
        raise RawError(NOTHING_NEW.format(folder, base))
    for path, lines in groupby(_read_added(raw), key=itemgetter(0)):
        for _, number, text in lines if _holds_looks(folder, path) else ():
            if not NO_TOKENS.search(text):
                yield from _find(text, f"{path}:{number}", (SHORT, NAMED))


def read_issue(text: str) -> Iterator[Raw]:
    """Return each color that an issue writes out."""
    for number, line in enumerate(text.splitlines(), 1):
        # A palette can be called Tomato, so a word is no color here.
        yield from _find(line, f"line {number}", (SHORT,))


def explain(found: Raw, kit: Kit) -> str:
    """Say which token to use in place of a color."""
    start = f"{found.place} writes out {found.color}."
    written = PLAIN.get(found.color.lower(), found.color.lower())
    color = read_color(written) if written.startswith(READABLE) else None
    if not color:
        more = f" {SEE_THROUGH}" if "(" in written else ""
        return f"{start} Use one of the kit's tokens.{more}"
    held = kit.colors[LIGHT]
    nearest = min(COLORS, key=lambda name: _distance(color, held[name]))
    token = f"var(--color-{nearest})"
    if held[nearest].lower() == color:
        return f"{start} Use {token}."
    return f"{start} The kit doesn't hold it. The nearest is {token}, {held[nearest]}."


def _read_added(raw: str) -> Iterator[tuple[str, int, str]]:
    """Return the file, the number and the text of each line that a diff adds."""
    path, lines = "", iter(raw.split("\n"))
    for line in lines:
        if line.startswith("+++ "):
            path = read_name(line) or ""
        elif header := HUNK.match(line):
            for number, added, text in read_hunk(lines, header):
                if added:
                    yield path, number, text


def _holds_looks(folder: Path, path: str) -> bool:
    """Say whether a file is one that should use the tokens."""
    name = PurePosixPath(path)
    if name.suffix.lower() not in LOOKS or name.is_relative_to(PLANNING_FOLDER):
        return False
    file = folder / path
    return not (file.is_file() and file.read_bytes().startswith(MADE.encode()))


def _find(text: str, place: str, set_as: Iterable[re.Pattern[str]]) -> Iterator[Raw]:
    """Return the colors of one line, each once."""
    found = SURE.findall(text)
    for value in SET.findall(text):
        found += [color for pattern in set_as for color in pattern.findall(value)]
    yield from (Raw(place, color) for color in dict.fromkeys(found))


def _distance(one: str, other: str) -> float:
    """Return how far apart two colors are."""
    return math.dist(bytes.fromhex(one[1:]), bytes.fromhex(other[1:]))
