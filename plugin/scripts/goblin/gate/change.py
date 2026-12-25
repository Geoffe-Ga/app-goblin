"""Read everything one pull request changes, or say that part of it is hidden."""

import hashlib
import re
from typing import Any, NamedTuple

from goblin.gate.parts import PullRequest, read_now
from goblin.github.client import Client, pick
from goblin.github.pulls import list_files

# How git names a file with nothing in it.
EMPTY_FILE = hashlib.sha1(b"blob 0\0", usedforsecurity=False).hexdigest()
# Files that hold no words and can't run, so there's nothing to read in them.
MEDIA = re.compile(
    r".*\.(?:avif|gif|ico|jpe?g|mp[34]|otf|png|ttf|wav|web[mp]|woff2?)", re.DOTALL
)


class ChangedFile(NamedTuple):
    """One file, under every name it has or had, and the lines that changed."""

    names: tuple[str, ...]
    patch: str
    is_clear: bool
    status: str = "modified"


def read_change(client: Client, pull: PullRequest) -> list[ChangedFile]:
    """Return every file that this commit changes.

    Raises:
        GitHubError: GitHub failed.
        IncompleteListError: GitHub left some files out.
        MovedOnError: The files belong to another commit.
    """
    files = list_files(client, pull.repo, pull.number)
    # The list of files names no commit, so ask afterwards whether it moved.
    read_now(client, pull)
    return [_from_github(file) for file in files]


def _from_github(file: Any) -> ChangedFile:
    """Keep what the rules look at."""
    parts = pick(file, "filename", "status", "sha", "additions", "deletions")
    old_name = file.get("previous_filename")
    patch = file.get("patch") or ""
    names = (parts["filename"], *([old_name] if old_name else []))
    return ChangedFile(names, patch, _is_clear(parts, patch), parts["status"])


def _is_clear(parts: dict[str, Any], patch: str) -> bool:
    """Say whether the patch shows all of the change.

    GitHub leaves the patch out when it's long or the file isn't text.
    """
    if not patch and not parts["additions"] and not parts["deletions"]:
        is_media = MEDIA.fullmatch(parts["filename"].lower())
        only_moved = parts["status"] == "renamed"
        return bool(is_media) or only_moved or parts["sha"] == EMPTY_FILE
    marks = [line[:1] for line in patch.split("\n")]
    shown = marks.count("+"), marks.count("-")
    return shown == (parts["additions"], parts["deletions"])
