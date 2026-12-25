"""Read which parts of the look the picks in DESIGN.md ask to change.

The picks stay there word for word, and an issue names its part of them. So a
reskin can't build something nobody picked, or leave a pick out.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from goblin.design.picks import design_file

# One round of picks, the way they're saved: a day, and a fence around the block.
ROUND = re.compile(
    r"^## (?P<day>[^\n]+)\n\n[^\n]+\n\n(?P<fence>`{3,})text\n"
    r"(?P<block>.*?)\n(?P=fence)$",
    re.DOTALL | re.MULTILINE,
)
# The page puts what to build under each pick. A list in a note has nothing there.
PART = re.compile(
    r"^(?P<number>\d+)\. (?P<name>[^:\n]+): (?P<option>[^\n]+)\n"
    r"(?P<under>(?: {3}.*\n?)+)",
    re.MULTILINE,
)
# The same line, with or without words under it.
TITLE = re.compile(
    r"^(?P<number>\d+)\. (?P<name>[^:\n]+): (?P<option>[^\n]+)$", re.MULTILINE
)
STAYS = (" (unchanged)", " (not picked, keep today)")
NOTE = re.compile(r"^ {3}My note: ", re.MULTILINE)


@dataclass(frozen=True)
class Part:
    """One pick that changes something, and where its words are."""

    name: str
    option: str
    number: int
    day: str


@dataclass(frozen=True)
class Look:
    """What the picks ask for, by the short name of each part.

    An app can get a new look more than once. An issue of an earlier round keeps its
    part, but only the newest round still needs its issues. "bare" holds the names of
    picks that somebody took the words from.
    """

    parts: dict[str, Part]
    newest: frozenset[str]
    bare: tuple[str, ...]


def read_look(app: Path) -> Look:
    """Return every part of an app's look that somebody asked to change.

    Raises:
        PicksError: A link leads out of the app's folder.
        OSError: The file can't be read.
        UnicodeDecodeError: It isn't text.
    """
    path = design_file(app)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    parts: dict[str, Part] = {}
    asked: dict[str, Part] = {}
    bare: dict[str, str] = {}
    for one in ROUND.finditer(text):
        asked = _read_round(one["day"], one["block"])
        parts |= asked
        bare |= {short_name(name): name for name in _find_bare(one["block"])}
    lost = tuple(name for short, name in bare.items() if short not in parts)
    return Look(parts, frozenset(asked), lost)


def _read_round(day: str, block: str) -> dict[str, Part]:
    """Return what one round changes. A part that stays counts if it has a note."""
    return {
        short_name(pick["name"]): Part(
            pick["name"], pick["option"], int(pick["number"]), day
        )
        for pick in PART.finditer(block)
        if not pick["option"].endswith(STAYS) or NOTE.search(pick["under"])
    }


def _find_bare(block: str) -> Iterator[str]:
    """Name the picks with no words under them.

    A numbered list in a note looks the same, but it doesn't go on with the number
    after the last pick's.
    """
    last = 0
    for title in TITLE.finditer(block):
        number = int(title["number"])
        if PART.match(block, title.start()):
            last = number
        elif number == last + 1:
            last = number
            if not title["option"].endswith(STAYS):
                yield title["name"]


def short_name(name: str) -> str:
    """Write the name of a part the way an issue does, like "home-layout"."""
    return "-".join(re.findall(r"\w+", name.lower()))
