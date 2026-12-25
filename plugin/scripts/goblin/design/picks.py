"""Keep the picks from a design page in DESIGN.md, word for word.

The page copies a block of text, and the person pastes it. Nothing here reads
meaning into it. It checks that the block arrived whole, and adds it unchanged.
"""

import re
from datetime import date
from pathlib import Path

from goblin.state.look import PLANNING_FOLDER

NAME = "DESIGN.md"
TITLE = b"# How it looks\n"
# The page writes these lines. The person's own words come after "Also:".
FIRST_LINE = re.compile(r"# .+ design overhaul: my picks")
PICK = re.compile(r"(\d+)\. [^:]+: .+")
THEIR_WORDS = "Also: "
LAST_PART = "Keep while building:"
LAST_LINE = "End of my picks."
WRONG_START = (
    'The first line should be the one that ends in "design overhaul: my picks".'
)
CUT_OFF = (
    f'The end is missing: the last line should be "{LAST_LINE}" '
    "Ask them to copy it again."
)
NO_PICKS = "There are no picks in it."


class PicksError(Exception):
    """The picks aren't safely in the file. The message says why."""


def design_file(folder: Path) -> Path:
    """Return where an app's picks belong, whether or not the file is there yet.

    Raises:
        PicksError: The folder holds no plan, or a link leads out of it.
    """
    if not (folder / PLANNING_FOLDER).is_dir():
        raise PicksError(f"{folder} has no {PLANNING_FOLDER}. Is it the app's folder?")
    path = folder / PLANNING_FOLDER / NAME
    if path.resolve() != folder.resolve() / path.relative_to(folder):
        raise PicksError(f"{path} is behind a link.")
    return path


def check_whole(block: bytes) -> None:
    """Refuse a block that lost its start, its end or a pick on the way.

    Raises:
        PicksError: The message says what's missing.
    """
    lines = block.decode(errors="replace").rstrip().splitlines()
    if not lines or not FIRST_LINE.fullmatch(lines[0].rstrip()):
        raise PicksError(WRONG_START)
    numbers = _pick_numbers(lines)
    if not numbers:
        raise PicksError(NO_PICKS)
    # A note can hold a numbered list too, so an extra number is no problem.
    if missing := {*range(1, max(numbers))} - {*numbers}:
        raise PicksError(f"Pick {min(missing)} is missing.")
    if LAST_PART not in lines or lines[-1] != LAST_LINE:
        raise PicksError(CUT_OFF)


def add_picks(path: Path, block: bytes, picked_on: date) -> bool:
    """Add a block to the end of the file, and read it back.

    Returns:
        Whether it was added. The same picks twice in a row are kept once.

    Raises:
        PicksError: What's in the file isn't what was pasted.
        OSError: The file can't be read or written.
    """
    fenced = _fence(block)
    held = path.read_bytes() if path.exists() else b""
    if held.endswith(fenced):
        return False
    before = TITLE if not held else b"" if held.endswith(b"\n") else b"\n"
    # The month is always in English: Python takes up the computer's language for
    # dates only when a program calls setlocale, and this one never does.
    heading = f"## {picked_on:%B} {picked_on.day}, {picked_on.year}\n".encode()
    words = b"The picks, word for word:\n"
    append(path, b"\n".join((before, heading, words, fenced)))
    if not path.read_bytes().endswith(fenced):
        raise PicksError(f"{path} doesn't hold what was pasted. Compare the two.")
    return True


def append(path: Path, part: bytes) -> None:
    """Write at the end of a file, and start the file if need be."""
    with path.open("ab") as file:
        file.write(part)


def _pick_numbers(lines: list[str]) -> list[int]:
    """Return the number in front of each pick, up to the person's own words."""
    numbers = []
    for line in lines:
        if line.startswith((THEIR_WORDS, LAST_PART)):
            break
        if pick := PICK.fullmatch(line):
            numbers.append(int(pick[1]))
    return numbers


def _fence(block: bytes) -> bytes:
    """Put a fence around the block that nothing in it can close."""
    longest = max(map(len, re.findall(rb"`+", block)), default=0)
    fence = b"`" * max(3, longest + 1)
    end = b"" if block.endswith(b"\n") else b"\n"
    return fence + b"text\n" + block + end + fence + b"\n"
