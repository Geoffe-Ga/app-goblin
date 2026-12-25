"""Say which keys and passwords an app needs, and never what they are.

The names come from .env.example and from the server's code. The values live on
Railway, where only the person types them.
"""

import ast
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from goblin.safety.quote import show_hidden
from goblin.safety.secrets import KEY_FILES, each_secret, git

EXAMPLE = ".env.example"
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
LINE = re.compile(rf"(?:export\s+)?(?P<name>{NAME.pattern})\s*=")
# Railway sets these by itself.
RAILWAYS_OWN = re.compile(r"PORT|RAILWAY_\w+")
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
    explained = dict(_explained(app / EXAMPLE))
    read = {name for path in _server_files(app) for name in _names_read(path)}
    return [
        Needed(name, explained.get(name) or UNEXPLAINED)
        for name in sorted(read | {*explained})
        if not RAILWAYS_OWN.fullmatch(name)
    ]


def find_in_code(app: Path, settled: Iterable[str] = ()) -> list[str]:
    """Name the place of each key or password in the files that git keeps.

    Args:
        app: A clone of the app's repo.
        settled: Places that the person looked at and that hold no secret.

    Raises:
        GitError: Git couldn't list the files.
        OSError: A file can't be read.
    """
    skipped = {*settled}
    listed = git(app, "ls-files", "-z").split("\0")
    paths = [name for name in listed if name and (app / name).is_file()]
    found = (place for name in paths for place in _places(app / name, name))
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
                yield entry["name"], " ".join(said)
            said = []


def _server_files(app: Path) -> Iterator[Path]:
    """Return the Python files that git keeps, without the tests."""
    for name in git(app, "ls-files", "-z", "--", "*.py").split("\0"):
        parts = PurePosixPath(name).parts
        if parts and "tests" not in parts and (app / name).is_file():
            yield app / name


def _names_read(path: Path) -> Iterator[str]:
    """Return each setting that some code reads from its surroundings."""
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError):
        return
    for node in ast.walk(tree):
        key = None
        if isinstance(node, ast.Subscript) and _is_environ(node.value):
            key = node.slice
        elif isinstance(node, ast.Call) and node.args and _reads(node.func):
            key = node.args[0]
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            yield key.value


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
