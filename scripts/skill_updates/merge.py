"""Keep the edits that a repo made to its own copy of a skill, and show both sides.

A file counts as edited when it matches no version that the source ever had. The
whole skill then stays as it is, because its files belong together, and the owner
decides about it in the pull request.
"""

import difflib
import re
from collections.abc import Collection, Iterable, Iterator, Mapping
from typing import NamedTuple

from skill_drift import as_code

from .target import File

# GitHub takes 65,536 characters in a description, with everything around these.
ROOM = 40_000
NOT_TEXT = "It isn't text, so it can't be shown here."
TOO_LONG = "It's too long to show here. Open both to compare them."
DROPPED = "The source doesn't have it any more."


class Sides(NamedTuple):
    """One edited file: what the repo holds, and what the source has now.

    The addresses are where a person can open each of them.
    """

    name: str
    yours: bytes
    theirs: bytes | None
    your_address: str
    their_address: str


def find_edited(
    held: Mapping[str, File], versions: Mapping[str, Collection[str]]
) -> tuple[str, ...]:
    """Return each file that a repo changed itself, by path.

    A file that never was at the source is only the repo's own, and no edit.
    """
    return tuple(
        path
        for path, file in sorted(held.items())
        if path in versions and file.blob not in versions[path]
    )


def show_edits(edits: Iterable[Sides], room: int = ROOM) -> Iterator[str]:
    """Show both versions of each file, for as long as there's room."""
    for sides in edits:
        shown = compare(sides)
        if len(shown) > room:
            shown = TOO_LONG
        room -= len(shown)
        links = f"[yours]({sides.your_address})"
        if sides.theirs is not None:
            links += f", [the source's]({sides.their_address})"
        yield f"{as_code(sides.name)} needs a decision: {links}\n\n{shown}"


def compare(sides: Sides) -> str:
    """Show what differs, folded away, with - for the repo and + for the source."""
    if sides.theirs is None:
        return DROPPED
    try:
        yours, theirs = sides.yours.decode(), sides.theirs.decode()
    except UnicodeDecodeError:
        return NOT_TEXT
    lines = difflib.unified_diff(
        yours.splitlines(), theirs.splitlines(), "yours", "the source's", lineterm=""
    )
    shown = "\n".join(lines)
    # Longer than any run of backticks inside, so nothing in a file can end it.
    fence = "`" * max(3, 1 + max(map(len, re.findall("`+", shown)), default=0))
    opening = "<details><summary>Both versions</summary>"
    return f"{opening}\n\n{fence}diff\n{shown}\n{fence}\n\n</details>"
