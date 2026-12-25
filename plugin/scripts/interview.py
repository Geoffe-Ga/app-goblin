"""Keep what a person says about their app, in their own words.

    idea    add their words and a short summary to IDEA.md

It only ever adds to the end of the file. The words come from a file and not
from the command line, so no shell can change them.

Exit codes: 0 added, 1 nothing was added, and why, 2 wrong command.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

from goblin.state.look import PLANNING_FOLDER

TITLE = b"# The idea\n"


class IdeaError(Exception):
    """The idea can't be written down as it was asked. Nothing was added."""


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Keep what a person says about their app, in their own words."
    )
    idea = parser.add_subparsers(dest="command", required=True).add_parser(
        "idea", help="add their words to IDEA.md"
    )
    idea.add_argument("--folder", type=Path, required=True, help="the app's folder")
    idea.add_argument(
        "--words", type=Path, required=True, help="a file with exactly what they said"
    )
    idea.add_argument(
        "--summary", type=Path, required=True, help="a file with a sentence or two"
    )
    idea.add_argument(
        "--asked", type=Path, help="a file with the questions these words answer"
    )
    idea.add_argument(
        "--date",
        type=date.fromisoformat,
        required=True,
        help="the day they said it, like 2026-12-24",
    )
    return parser


def idea_file(folder: Path) -> Path:
    """Return where an app's idea belongs, whether or not it's there yet.

    Raises:
        IdeaError: The folder isn't there, or a link leads out of it.
    """
    if not folder.is_dir():
        raise IdeaError(f"{folder} isn't a folder. Nothing was added.")
    kept = folder / PLANNING_FOLDER
    # A plan can lie loose in its folder. A new docs/goblin would hide it.
    loose = any((folder / name).is_file() for name in ("IDEA.md", "DECISIONS.md"))
    path = (folder if loose and not kept.is_dir() else kept) / "IDEA.md"
    if path.resolve() != folder.resolve() / path.relative_to(folder):
        raise IdeaError(f"{path} is behind a link. Nothing was added.")
    return path


def read_input(path: Path) -> bytes:
    """Return what a file holds.

    Raises:
        IdeaError: There's nothing in it.
        OSError: It can't be read.
    """
    held = path.read_bytes()
    if not held.strip():
        raise IdeaError(f"{path} is empty. Nothing was added.")
    return held


def quote(words: bytes) -> bytes:
    """Put a quote mark in front of each line, and leave it alone after that.

    A line break at the very end closes the last line. It doesn't start another.
    """
    lines = words.removesuffix(b"\n").split(b"\n")
    return b"".join(b"> " + line + b"\n" for line in lines)


def entry(
    words: bytes, summary: bytes, said_on: date, asked: bytes | None = None
) -> bytes:
    """Return one dated part of the idea file.

    The questions and the words are quoted, and the summary becomes one line.
    So none of them can bring a heading in.
    """
    heading = f"## {said_on:%B} {said_on.day}, {said_on.year}\n".encode()
    in_short = b"**In short:** " + b" ".join(summary.split()) + b"\n"
    questions = (b"**App Goblin asked:**\n", quote(asked)) if asked else ()
    said = (b"**In their words:**\n", quote(words))
    return b"\n".join((heading, in_short, *questions, *said))


def add_to(path: Path, part: bytes) -> None:
    """Add a part to the end of the idea file, and start the file if need be."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as idea:
        idea.seek(0)
        held = idea.read()
        before = TITLE if not held else b"" if held.endswith(b"\n") else b"\n"
        idea.write(before + b"\n" + part)


def main(argv: list[str] | None = None) -> int:
    """Add to the idea, or say why nothing was added."""
    options = build_parser().parse_args(argv)
    try:
        path = idea_file(options.folder)
        words, summary = read_input(options.words), read_input(options.summary)
        asked = read_input(options.asked) if options.asked else None
        add_to(path, entry(words, summary, options.date, asked))
    except (IdeaError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Added to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
