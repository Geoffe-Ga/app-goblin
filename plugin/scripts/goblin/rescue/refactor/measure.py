"""Count the ways through each function of an app. More ways are harder to change.

One way leads through a function with no choices in it, and each "if", loop and "or"
adds one more. Up to 10 is easy to follow, and App Goblin's own checks stop there.
"""

import ast
import warnings
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from goblin.gate.risk import HARMLESS
from goblin.rescue.files import Place
from goblin.rescue.refactor import braces

EASY = 10
PYTHON = ".py"
# Code that nothing here can count.
OTHERS = frozenset({".erb", ".ex", ".exs", ".lua", ".pl", ".r", ".rb", ".scala"})
# A tool wrote a file with lines this long, or packed it. Nobody edits it by hand.
LONGEST_LINE = 2000
OUTSIDE = "the code outside its functions"

CANT_COUNT = "{}, because its language can't be counted here"
CANT_READ = "{}, because Python can't read it"
PACKED = "{}, because a tool wrote or packed it"

BRANCHES = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Function:
    """One function, where it is and how many ways lead through it."""

    name: str
    line: int
    end: int
    ways: int
    # Where its first line of code can go in the text, if anywhere.
    body: int | None = field(default=None, compare=False)

    @property
    def over(self) -> int:
        """Return how many ways there are beyond what's easy to follow."""
        return max(0, self.ways - EASY)


@dataclass
class Measured:
    """The functions of every file that could be read, and what couldn't."""

    files: dict[str, list[Function]] = field(default_factory=dict)
    unread: list[str] = field(default_factory=list)


def measure(texts: Mapping[str, str]) -> Measured:
    """Count the ways through every function of an app's own code.

    Args:
        texts: What each file holds, by its path. Tests and pages are passed over.
    """
    found = Measured()
    for path, text in sorted(texts.items()):
        ending = PurePosixPath(path).suffix.lower()
        if HARMLESS.fullmatch(path.lower()) or ending not in (
            braces.ENDINGS | OTHERS | {PYTHON}
        ):
            continue
        if ending in OTHERS:
            found.unread.append(CANT_COUNT.format(Place(path)))
        elif any(len(line) > LONGEST_LINE for line in text.splitlines()):
            found.unread.append(PACKED.format(Place(path)))
        elif (functions := _read(text, ending)) is None:
            found.unread.append(CANT_READ.format(Place(path)))
        else:
            found.files[path] = functions
    return found


def _read(text: str, ending: str) -> list[Function] | None:
    """Return the functions of one file, or None when it isn't whole."""
    if ending != PYTHON:
        return _read_braces(text, ending)
    try:
        with warnings.catch_warnings(action="ignore"):
            tree = ast.parse(text)
        starts = _find_lines(text)
        functions = [
            _count(node, text, starts)
            for node in ast.walk(tree)
            if isinstance(node, FUNCTIONS)
        ]
        outside = 1 + sum(_ways_in(tree))
    except (SyntaxError, ValueError, RecursionError):
        return None
    return [*functions, _outside(text, outside)]


def _outside(text: str, ways: int) -> Function:
    """Count what stands in no function as one more. Some apps have nothing else."""
    return Function(OUTSIDE, 1, len(text.splitlines()), ways)


def _find_lines(text: str) -> list[int]:
    """Return where each line begins, the way Python counts lines."""
    return [0, *(place + 1 for place, mark in enumerate(text) if mark == "\n")]


def _count(
    node: ast.FunctionDef | ast.AsyncFunctionDef, text: str, starts: Sequence[int]
) -> Function:
    """Return one Python function with the ways through it."""
    first = node.body[0]
    start = starts[first.lineno - 1]
    # Python counts the bytes before it, and a letter can take more than one.
    line = text[start:].partition("\n")[0].encode("utf-8", errors="replace")
    body = start + len(line[: first.col_offset].decode("utf-8", errors="replace"))
    ways = 1 + sum(_ways_in(node))
    return Function(node.name, node.lineno, node.end_lineno or node.lineno, ways, body)


def _ways_in(node: ast.AST) -> Iterator[int]:
    """Yield the ways that each part adds, without the functions inside."""
    for part in ast.iter_child_nodes(node):
        if not isinstance(part, FUNCTIONS):
            yield _ways_of(part)
            yield from _ways_in(part)


def _ways_of(part: ast.AST) -> int:
    """Return how many ways one part of the code adds by itself."""
    if isinstance(part, BRANCHES):
        return 1
    if isinstance(part, ast.BoolOp):
        return len(part.values) - 1
    if isinstance(part, ast.comprehension):
        return 1 + len(part.ifs)
    return len(part.cases) if isinstance(part, ast.Match) else 0


def _read_braces(text: str, ending: str) -> list[Function]:
    """Return the functions of code that's written with braces."""
    blocks, outside = braces.find_blocks(text, ending)
    functions = []
    for block in sorted(blocks, key=lambda each: each.start):
        line, end = (1 + text.count("\n", 0, at) for at in (block.start, block.end))
        name = block.name or "a function with no name"
        functions.append(Function(name, line, end, block.ways, block.start + 1))
    return [*functions, _outside(text, outside)]
