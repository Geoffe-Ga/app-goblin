"""Tell a new package from a changed setting, in the files that hold both.

`pyproject.toml` and `package.json` list the packages, and they also say how strict
the checks are. A yes to a new package is no yes to a weaker check.
"""

import json
import tomllib
from collections.abc import Callable
from contextlib import suppress
from typing import Any
from urllib.parse import quote as escape

from goblin.gate.change import ChangedFile
from goblin.gate.parts import PullRequest
from goblin.github.client import Client, pick
from goblin.state.look import bytes_on_github

CHANGED_IN_PLACE = "modified"
# Lists of packages, and the app's own version. Nothing else in the file is.
IN_PYPROJECT = (
    ("project", "version"),
    ("project", "dependencies"),
    ("project", "optional-dependencies"),
    ("dependency-groups",),
    ("tool", "poetry", "version"),
    ("tool", "poetry", "dependencies"),
    ("tool", "poetry", "dev-dependencies"),
    ("tool", "poetry", "group"),
    ("tool", "uv", "dev-dependencies"),
)
IN_PACKAGE_JSON = (
    ("version",),
    ("dependencies",),
    ("devDependencies",),
    ("optionalDependencies",),
    ("peerDependencies",),
)
Read = Callable[[str], Any]
FILES: dict[str, tuple[Read, tuple[tuple[str, ...], ...]]] = {
    "pyproject.toml": (tomllib.loads, IN_PYPROJECT),
    "package.json": (json.loads, IN_PACKAGE_JSON),
}


def changed_settings(
    client: Client, pull: PullRequest, files: list[ChangedFile]
) -> list[str]:
    """Return each of these files that changes more than its packages.

    One that's new, gone, moved or unreadable counts, because there's nothing to
    compare it with.

    Raises:
        GitHubError: GitHub couldn't show a file.
    """
    held = [file for file in files if any(map(_kind, file.names))]
    in_place = [file.names[0] for file in held if file.status == CHANGED_IN_PLACE]
    start = find_start(client, pull) if in_place else ""
    return [
        file.names[0]
        for file in held
        if file.names[0] not in in_place or _differs(client, pull, file.names[0], start)
    ]


def _kind(name: str) -> str:
    """Return which of the two files this is, or nothing."""
    last = name.rsplit("/", 1)[-1].lower()
    return last if last in FILES else ""


def find_start(client: Client, pull: PullRequest) -> str:
    """Return the commit that the pull request's changes start from."""
    found = client.request("GET", f"/repos/{pull.repo}/pulls/{pull.number}")
    base = pick(pick(found, "base")["base"], "sha")["sha"]
    path = f"/repos/{pull.repo}/compare/{base}...{pull.commit}"
    start = pick(client.request("GET", path), "merge_base_commit")
    return str(pick(start["merge_base_commit"], "sha")["sha"])


def _differs(client: Client, pull: PullRequest, name: str, start: str) -> bool:
    """Say whether a file's settings changed, or can't be read."""
    before, after = read_both(client, pull, name, start)
    with suppress(ValueError, RecursionError):
        return _settings(name, before) != _settings(name, after)
    return True


def read_both(
    client: Client, pull: PullRequest, name: str, start: str
) -> tuple[bytes, bytes]:
    """Return what a file held at the start, and what it holds in the pull request.

    Raises:
        GitHubError: GitHub couldn't show it.
    """
    path = f"/repos/{pull.repo}/contents/{escape(name)}?ref="
    return (
        bytes_on_github(client, f"{path}{start}"),
        bytes_on_github(client, f"{path}{pull.commit}"),
    )


def _settings(name: str, held: bytes) -> str:
    """Return everything in a file but its packages, in one fixed order.

    As text, because Python takes `true` and `1` for the same thing.
    """
    read, packages = FILES[_kind(name)]
    found = read(held.decode())
    for path in packages:
        _drop(found, path)
    return json.dumps(found, sort_keys=True, default=repr)


def _drop(found: Any, path: tuple[str, ...]) -> None:
    """Take one list out, and leave what's around it."""
    *parents, last = path
    for parent in parents:
        found = found.get(parent) if isinstance(found, dict) else None
    if isinstance(found, dict):
        found.pop(last, None)
