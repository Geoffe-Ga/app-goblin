"""Read a text that's made of named parts, like "**Why:** it keeps bookings safe".

What a part says starts on the same line as its name. So an empty part can't
borrow the words of whatever comes after it.
"""

import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
NOT_WORDS = re.compile(r"[^\w/]+")
# These fill a place and say nothing.
FILLERS = frozenset(
    {"", "n/a", "na", "no", "none", "not applicable", "nothing", "tba", "tbd", "todo"}
)


def read_parts(text: str, names: tuple[str, ...]) -> list[tuple[str, str]]:
    """Return the name of each part that's there and its words, in order.

    A comment that GitHub hides is no part of it.
    """
    label = re.compile(
        rf"^[ \t]*(?:[-*][ \t]+)?\*\*({'|'.join(map(re.escape, names))})"
        r"(?::\*\*|\*\*:)(.*)$",
        re.IGNORECASE | re.MULTILINE,
    )
    spelled = {name.casefold(): name for name in names}
    return [
        (spelled[name.casefold()], words.strip())
        for name, words in label.findall(COMMENT.sub("", text))
    ]


def says_something(words: str) -> bool:
    """Say whether words do more than fill the place."""
    return NOT_WORDS.sub(" ", words).strip().casefold() not in FILLERS


def check_file(path: Path, find: Callable[[str], Iterable[str]], fine: str) -> int:
    """Print every problem in a file, or that it's fine, and return the exit code."""
    try:
        problems = [*find(path.read_bytes().decode("utf-8", "replace"))]
    except OSError as error:
        problems = [str(error)]
    if problems:
        print(*problems, sep="\n", file=sys.stderr)
        return 1
    print(fine)
    return 0
