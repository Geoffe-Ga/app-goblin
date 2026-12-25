"""Look at a repo, and never read "can't reach it" as "it's empty"."""

import argparse
import re
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError, HelperError, pick

NAME = re.compile(r"[A-Za-z0-9-]+/(?!\.{1,2}$)[A-Za-z0-9._-]+")
WRONG_NAME = "write the repo as owner/name"
NO_ACCESS = (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND)


class OutOfReachError(HelperError):
    """The repo doesn't exist, or this key can't see it."""

    exit_code = 3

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


def is_no_access(error: GitHubError) -> bool:
    """Say whether GitHub refused the key, and not only for now."""
    return error.status in NO_ACCESS and not error.rate_limited


def look_at_repo(client: Client, repo: str) -> dict[str, Any]:
    """Return what a script needs to know about a repo.

    Raises:
        OutOfReachError: There is no such repo, or no access to it.
        GitHubError: GitHub failed in another way.
    """
    try:
        return _facts(client, repo) | {"empty": _is_empty(client, repo)}
    except GitHubError as error:
        if is_no_access(error):
            raise OutOfReachError(repo, error) from error
        raise


def find_cause(client: Client, repo: str, error: HelperError) -> HelperError:
    """Tell a repo that's out of reach from a missing thing inside it.

    GitHub answers both with the same 404, so ask about the repo by itself.
    """
    if not isinstance(error, GitHubError) or not is_no_access(error):
        return error
    try:
        _facts(client, repo)
    except GitHubError as refusal:
        if is_no_access(refusal):
            return OutOfReachError(repo, refusal)
    return error


def _facts(client: Client, repo: str) -> dict[str, Any]:
    """Pick the useful parts of GitHub's description of a repo."""
    found = client.request("GET", f"/repos/{repo}")
    facts = pick(found, "full_name", "default_branch", "private")
    return {"repo": facts.pop("full_name")} | facts


def _is_empty(client: Client, repo: str) -> bool:
    """Ask for one commit, because the size GitHub reports is hours behind."""
    try:
        client.request("GET", f"/repos/{repo}/commits?per_page=1")
    except GitHubError as error:
        if error.status == HTTPStatus.CONFLICT:
            return True
        raise
    return False
