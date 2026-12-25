"""Look at a repo, and never read "can't reach it" as "it's empty"."""

import argparse
import re
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError

NAME = re.compile(r"[A-Za-z0-9-]+/(?!\.{1,2}$)[A-Za-z0-9._-]+")
WRONG_NAME = "write the repo as owner/name"
NO_ACCESS = (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND)


class OutOfReachError(Exception):
    """The repo doesn't exist, or this key can't see it."""

    def __init__(self, repo: str, refusal: GitHubError) -> None:
        """Name the repo and pass on what GitHub said."""
        super().__init__(
            f"Can't reach {repo}: it doesn't exist, or this key has no access "
            f"to it. {refusal}"
        )


def repo_name(text: str) -> str:
    """Accept owner/name and nothing else, so a name can't become an address."""
    if not NAME.fullmatch(text):
        raise argparse.ArgumentTypeError(WRONG_NAME)
    return text


def look_at_repo(client: Client, repo: str) -> dict[str, Any]:
    """Return what a script needs to know about a repo.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        GitHubError: GitHub failed in another way.
    """
    try:
        found = client.request("GET", f"/repos/{repo}")
        empty = _is_empty(client, repo)
    except GitHubError as error:
        if error.status in NO_ACCESS:
            raise OutOfReachError(repo, error) from error
        raise
    try:
        return {
            "repo": found["full_name"],
            "default_branch": found["default_branch"],
            "private": found["private"],
            "empty": empty,
        }
    except (KeyError, TypeError) as error:
        missing = error.args[0]
        raise GitHubError(HTTPStatus.OK, f"no {missing} in it") from error


def _is_empty(client: Client, repo: str) -> bool:
    """Ask for one commit, because the size GitHub reports is hours behind."""
    try:
        client.request("GET", f"/repos/{repo}/commits?per_page=1")
    except GitHubError as error:
        if error.status == HTTPStatus.CONFLICT:
            return True
        raise
    return False
