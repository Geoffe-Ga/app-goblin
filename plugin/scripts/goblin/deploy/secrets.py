"""Say which keys and passwords an app needs, and never what they are.

The names come from .env.example and from the server's code. The values live on
Railway, where only the person types them.
"""

import ast
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from textwrap import shorten

from goblin.safety.quote import show_hidden
from goblin.safety.secrets import KEY_FILES, each_secret, git

EXAMPLE = ".env.example"
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
LINE = re.compile(rf"(?:export\s+)?(?P<name>{NAME.pattern})\s*=")
# Railway and the container set these by themselves.
ALREADY_SET = re.compile(
    r"PORT|RAILWAY_\w+|HOME|HOSTNAME|LANG|PATH|PWD|PYTHON\w+|TMPDIR|USER"
)
TESTS = re.compile(r"(.*/)?(tests/.*|test_[^/]*|conftest\.py)")
# The words come from the app's repo, so a long text isn't passed on.
LONGEST_REASON = 200
UNEXPLAINED = "The code reads it, and .env.example doesn't say what it's for."


@dataclass(frozen=True)
class Needed:
    """One setting that the app reads when it starts or runs."""

    name: str
    reason: str


def find_needed(app: Path) -> list[Needed]:
    """List every setting the app reads, with what .env.example says of it.

    Raises:
        OSError: A file can't be read.
    """
    examples = [app / EXAMPLE, *sorted(app.glob(f"*/{EXAMPLE}"))]
    explained = {name: why for path in examples for name, why in _explained(path)}
    read = {name for path in _server_files(app) for name in _names_read(path)}
    return [
        Needed(name, explained.get(name) or UNEXPLAINED)
        for name in sorted(read | {*explained})
        if not ALREADY_SET.fullmatch(name)
    ]


def find_in_code(app: Path, settled: Iterable[str] = ()) -> list[str]:
    """Name the place of each key or password in the files that git keeps or would add.

    Args:
        app: A clone of the app's repo.
        settled: Places that the person looked at and that hold no secret.

    Raises:
        GitError: Git couldn't list the files.
        OSError: A file can't be read.
    """
    skipped = {*settled}
    found = (each for name in _files(app) for each in _places(app / name, name))
    return [f"{kind}: {place}" for kind, place in found if place not in skipped]


def _explained(path: Path) -> Iterator[tuple[str, str]]:
    """Return each name in .env.example with the comment above it."""
    if not path.is_file():
        return
    said: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            said.append(line.lstrip("# ").strip())
        else:
            if entry := LINE.match(line.strip()):
                reason = shorten(show_hidden(" ".join(said)), LONGEST_REASON)
                yield entry["name"], reason
            said = []


def _server_files(app: Path) -> Iterator[Path]:
    """Return the app's Python files, without the tests."""
    for name in _files(app):
        if name.endswith(".py") and not TESTS.fullmatch(name):
            yield app / name


def _files(app: Path) -> Iterator[str]:
    """Return the files that git keeps, and the new ones that it would add."""
    every = ("--cached", "--others", "--exclude-standard")
    for name in git(app, "ls-files", "-z", *every).split("\0"):
        if name and (app / name).is_file():
            yield name


def _names_read(path: Path) -> Iterator[str]:
    """Return each setting that some code reads from its surroundings."""
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError):
        return
    for node in ast.walk(tree):
        key = _key_read(node)
        name = key.value if isinstance(key, ast.Constant) else None
        if isinstance(name, str) and NAME.fullmatch(name):
            yield name


def _key_read(node: ast.AST) -> ast.expr | None:
    """Return what some code uses to name a setting, if that's what it reads."""
    if isinstance(node, ast.Subscript) and _is_environ(node.value):
        return node.slice
    if isinstance(node, ast.Call) and node.args and _reads(node.func):
        return node.args[0]
    return None


def _is_environ(node: ast.expr) -> bool:
    """Say whether this is os.environ."""
    return ast.unparse(node) in {"os.environ", "environ"}


def _reads(node: ast.expr) -> bool:
    """Say whether this is a way to read one setting."""
    if isinstance(node, ast.Attribute) and node.attr == "get":
        return _is_environ(node.value)
    return ast.unparse(node) in {"os.getenv", "getenv"}


def _places(path: Path, name: str) -> Iterator[tuple[str, str]]:
    """Return the kind and the place of each secret in one file."""
    shown = show_hidden(name)
    if KEY_FILES.fullmatch(path.name):
        yield "A kind of file that holds keys", shown
        return
    text = path.read_text(encoding="utf-8", errors="replace")
    for number, line in enumerate(text.splitlines(), start=1):
        for found, ending, _ in each_secret(line):
            yield found.title, f"{shown}:{number}{ending}"
