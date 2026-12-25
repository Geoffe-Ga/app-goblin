"""Read rules, approvals and settings from the main branch, and only from there.

A pull request can change any file, its own judge's rules included. So a script
or a skill that acts on a file asks for it here. The copy in a pull request, or
in a folder where one is checked out, is only something to read.
"""

from http import HTTPStatus
from pathlib import PurePosixPath
from urllib.parse import quote as escape

from goblin.github.client import Client, GitHubError, HelperError
from goblin.github.repo import find_cause
from goblin.state.look import bytes_on_github

WRONG_PATH = (
    "{!r} isn't a file's path. Write it from the top, like docs/goblin/SPEC.md."
)
NOT_THERE = "{} isn't on the main branch. A copy anywhere else doesn't count."
NOT_TEXT = "{} isn't readable text"


class NotOnMainError(HelperError):
    """The main branch has no such file, so there's nothing to go by."""


def trusted_path(path: str) -> str:
    """Accept a path inside the repo, so that it can't become another address.

    Raises:
        NotOnMainError: It leads somewhere else.
    """
    parts = PurePosixPath(path).parts
    if not parts or "/" in parts or ".." in parts or "\\" in path:
        raise NotOnMainError(WRONG_PATH.format(path))
    return "/".join(parts)


def fetch(client: Client, repo: str, name: str) -> bytes:
    """Get a file from the main branch, or say why it can't be had."""
    try:
        return bytes_on_github(client, f"/repos/{repo}/contents/{escape(name)}")
    except GitHubError as error:
        cause = find_cause(client, repo, error)
        if cause is error and error.status == HTTPStatus.NOT_FOUND:
            raise NotOnMainError(NOT_THERE.format(name)) from error
        raise cause from error


def read_from_main(client: Client, repo: str, path: str) -> str:
    """Return what a file says on the repo's main branch.

    GitHub answers with the main branch when no branch is named. None is ever
    named here, so there's no way to ask for a pull request's copy.

    Raises:
        NotOnMainError: The file isn't there. Nothing else is tried.
        OutOfReachError: There is no such repo, or no access to it.
        GitHubError: GitHub failed, or the file isn't text.
    """
    name = trusted_path(path)
    held = fetch(client, repo, name)
    try:
        return held.decode("utf-8")
    except UnicodeDecodeError as error:
        raise GitHubError(HTTPStatus.OK, NOT_TEXT.format(name)) from error
