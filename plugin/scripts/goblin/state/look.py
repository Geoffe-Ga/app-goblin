"""Find an app's planning files, in a folder here or in a repo on GitHub."""

import base64
import re
from http import HTTPStatus
from pathlib import Path
from typing import Any

from goblin.github.client import Client, GitHubError
from goblin.github.repo import look_at_repo
from goblin.state.steps import Found

PLANNING_FOLDER = "docs/goblin"
PLANNING_FILES = ("IDEA.md", "DECISIONS.md", "SPEC.md", "SCOPE.md", "DESIGN.md")

# The interview adds this section to IDEA.md. The words around "interview" are a
# short list, because an idea can be about interviews.
ANSWERS = re.compile(
    r"^##[ \t]+(?:(?:the|first|second)[ \t]+)?interview(?:[ \t]+answers)?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)


def look_in_folder(folder: Path) -> Found:
    """Read the planning files in docs/goblin, or loose in the folder itself.

    Raises:
        OSError: The folder isn't there, or can't be read.
    """
    # Listing it first makes a wrong path fail, where asking for one file wouldn't.
    names = {path.name for path in folder.iterdir()}
    kept = folder / PLANNING_FOLDER
    if not kept.is_dir():
        kept = folder
    files = frozenset(name for name in PLANNING_FILES if _holds_words(kept / name))
    idea = (kept / "IDEA.md").read_bytes() if "IDEA.md" in files else b""
    return Found(files, _has_answers(idea), ".git" in names)


def look_in_repo(client: Client, repo: str) -> Found:
    """Read the planning files on a repo's default branch.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        GitHubError: GitHub failed in another way.
    """
    if look_at_repo(client, repo)["empty"]:
        return Found()
    address = f"/repos/{repo}/contents/{PLANNING_FOLDER}"
    files = _files_on_github(client, address)
    idea = _bytes_on_github(client, address) if "IDEA.md" in files else b""
    return Found(files, _has_answers(idea), has_repo=True)


def _holds_words(path: Path) -> bool:
    """Say whether a file is there with something in it."""
    return path.is_file() and path.stat().st_size > 0


def _has_answers(idea: bytes) -> bool:
    """Say whether IDEA.md has a section for the interview."""
    text = idea.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return ANSWERS.search(text) is not None


def _files_on_github(client: Client, address: str) -> frozenset[str]:
    """List the planning files in the repo's folder, which may not exist."""
    try:
        listed = client.request("GET", address)
    except GitHubError as error:
        # The repo was reached a moment ago, so only the folder is missing.
        if error.status == HTTPStatus.NOT_FOUND:
            return frozenset()
        raise
    if not isinstance(listed, list):
        raise GitHubError(HTTPStatus.OK, f"{PLANNING_FOLDER} isn't a folder")
    return frozenset(
        entry["name"]
        for entry in listed
        if isinstance(entry, dict)
        and entry.get("type") == "file"
        and entry.get("name") in PLANNING_FILES
        and entry.get("size")
    )


def _bytes_on_github(client: Client, address: str) -> bytes:
    """Return what IDEA.md holds."""
    answer: Any = client.request("GET", f"{address}/IDEA.md")
    try:
        # GitHub breaks the text into lines, which the decoder skips.
        return base64.b64decode(answer["content"])
    except (KeyError, TypeError, ValueError) as error:
        raise GitHubError(HTTPStatus.OK, "can't read IDEA.md in it") from error
