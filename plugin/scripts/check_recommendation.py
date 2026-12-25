"""Check that every recommendation in a file comes with the case against it.

    check_recommendation.py draft.md

It can tell that a part is missing, and not whether it's any good.
Exit codes: 0 nothing is missing, 1 something is, 2 wrong command.
"""

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path

from goblin.teaching.parts import read_parts, says_something

PICK, WHY = "My pick", "Why"
AGAINST, CHANGE = "The best case against it", "What would change my mind"
PARTS = (PICK, WHY, AGAINST, CHANGE)

Recommendation = dict[str, str]


def read_recommendations(text: str) -> list[Recommendation]:
    """Return the parts of each recommendation. A pick starts a new one."""
    found: list[Recommendation] = []
    for name, words in read_parts(text, PARTS):
        if name == PICK or not found:
            found.append({})
        found[-1].setdefault(name, words)
    return found


def find_problems(text: str) -> Iterator[str]:
    """Name everything that a recommendation lacks."""
    found = read_recommendations(text)
    if not found:
        yield f"There's no recommendation here. Start it with **{PICK}:**."
    for number, parts in enumerate(found, 1):
        for name in PARTS:
            if not says_something(parts.get(name, "")):
                yield f"Recommendation {number} doesn't say **{name}:**."
        if says_something(parts.get(WHY, "")) and parts[WHY] == parts.get(AGAINST):
            yield f"Recommendation {number} gives its reason as the case against it."


def main(argv: list[str] | None = None) -> int:
    """Check one file, and name what's missing."""
    parser = argparse.ArgumentParser(
        description="Check that a recommendation comes with the case against it."
    )
    parser.add_argument("draft", type=Path, help="a file with what you'll say")
    draft = parser.parse_args(argv).draft
    try:
        problems = [*find_problems(draft.read_bytes().decode("utf-8", "replace"))]
    except OSError as error:
        problems = [str(error)]
    if problems:
        print(*problems, sep="\n", file=sys.stderr)
        return 1
    print("Nothing is missing. Leave the choice with them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
