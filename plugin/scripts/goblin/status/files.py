"""Read and save one small file on GitHub, and never over someone else's change."""

import base64
from http import HTTPStatus

from goblin.github.client import Client, GitHubError, pick


def read_file(
    client: Client, repo: str, path: str, commit: str = "HEAD"
) -> tuple[bytes, str] | None:
    """Return what a file holds and its version, or None when it isn't there.

    The repo has to be within reach, because GitHub answers both with a 404.

    Raises:
        GitHubError: GitHub failed.
    """
    try:
        found = client.request("GET", f"{_address(repo, path)}?ref={commit}")
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            return None
        raise
    file = pick(found, "content", "sha")
    # GitHub breaks the text into lines, which the decoder skips.
    return base64.b64decode(str(file["content"])), str(file["sha"])


def save_file(
    client: Client, repo: str, path: str, held: bytes, version: str | None, why: str
) -> None:
    """Save a file in one commit.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        path: The file, named from the top of the repo.
        held: What it should hold.
        version: The version that was read, or None for a new file. GitHub refuses
            when someone else changed it meanwhile.
        why: The commit's message.

    Raises:
        GitHubError: GitHub refused, and nothing was saved.
    """
    change = {"message": why, "content": base64.b64encode(held).decode()}
    if version:
        change["sha"] = version
    client.request("PUT", _address(repo, path), change)


def _address(repo: str, path: str) -> str:
    """Return where a file is."""
    return f"/repos/{repo}/contents/{path}"
