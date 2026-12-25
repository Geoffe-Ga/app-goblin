"""Check that a pull request says what changed, why, and how to undo it.

    check_pr_text.py text.md

It can tell that a part is missing, and not whether its words are plain.
Exit codes: 0 nothing is missing, 1 something is, 2 wrong command.
"""

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path

from goblin.teaching.parts import check_file, read_parts, says_something

PARTS = ("What changed for you", "Why", "How to undo it")


def find_problems(text: str) -> Iterator[str]:
    """Name every part that isn't there or says nothing."""
    said = {name for name, words in read_parts(text, PARTS) if says_something(words)}
    for name in PARTS:
        if name not in said:
            yield f"The text doesn't say **{name}:**."


def main(argv: list[str] | None = None) -> int:
    """Check one file, and name what's missing."""
    parser = argparse.ArgumentParser(
        description="Check that a pull request says what changed, and how to undo it."
    )
    parser.add_argument("text", type=Path, help="a file with the pull request's text")
    return check_file(
        parser.parse_args(argv).text, find_problems, "Every part is there."
    )


if __name__ == "__main__":
    sys.exit(main())
