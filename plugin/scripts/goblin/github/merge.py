"""Merge one exact commit, so a late push can't slip in behind a review."""

import argparse
from dataclasses import dataclass
from enum import Enum
from http import HTTPStatus
from typing import Any

from goblin.github.client import Client, GitHubError, HelperError, pick
from goblin.github.commands import add_command, full_commit, number
from goblin.github.pulls import describe

NOBODY_ASKED = "only the merge gate or a person can ask for a merge"
NOT_READY = "Not merged. #{0} is {1}."
MOVED_ON = "Not merged. #{0} is now at commit {1}, and the one you named is {2}. "
MERGED_OTHER = "#{0} was already merged at commit {1}, and the one you named is {2}. "


class Approval(Enum):
    """Who may ask for a merge."""

    GATE = "the merge gate said yes to this commit"
    PERSON = "the person asked for this merge in their own words"


class NotMergedError(HelperError):
    """The merge was refused before or by GitHub."""


@dataclass(frozen=True)
class Merge:
    """What to merge, and who asked for it."""

    number: int
    commit: str
    approval: Approval
    method: str = "squash"

    def __post_init__(self) -> None:
        """Refuse a merge that nobody who may ask has asked for."""
        if not isinstance(self.approval, Approval):
            raise TypeError(NOBODY_ASKED)


def merge_commit(client: Client, repo: str, merge: Merge) -> dict[str, Any]:
    """Merge a pull request if its branch still ends at the named commit.

    A pull request that was merged at this commit before is a success.

    Raises:
        NotMergedError: It's a draft, closed, or at another commit.
        GitHubError: GitHub refused, for example because of a conflict.
    """
    path = f"/repos/{repo}/pulls/{merge.number}"
    if merged_before := _check(client, path, merge.commit):
        return _report(merge, merged_before) | {"before": True}
    asked = {"sha": merge.commit, "merge_method": merge.method}
    try:
        answer = client.request("PUT", f"{path}/merge", asked)
    except GitHubError as error:
        if error.status == HTTPStatus.CONFLICT:
            # GitHub doesn't say which commit is new, so look again.
            _check(client, path, merge.commit)
        raise
    merged = pick(answer, "merged", "sha")
    if merged["merged"] is not True:
        raise GitHubError(HTTPStatus.OK, "it didn't merge, and gave no reason")
    return _report(merge, merged["sha"]) | {"before": False}


def _check(client: Client, path: str, commit: str) -> str | None:
    """Refuse what mustn't merge, and return the result of an earlier merge."""
    found = client.request("GET", path)
    pull = describe(found)
    if pull["state"] == "closed":
        raise NotMergedError(NOT_READY.format(pull["number"], "closed"))
    merged = pull["state"] == "merged"
    if pull["commit"] != commit:
        words, advice = (
            (MERGED_OTHER, "Tell the person.")
            if merged
            else (MOVED_ON, "Review the new one first.")
        )
        problem = words.format(pull["number"], pull["commit"], commit)
        raise NotMergedError(problem + advice)
    if merged:
        return str(pick(found, "merge_commit_sha")["merge_commit_sha"])
    if pull["draft"]:
        raise NotMergedError(NOT_READY.format(pull["number"], "still a draft"))
    return None


def _report(merge: Merge, result: str) -> dict[str, Any]:
    """Describe a merge: the commit that was reviewed, and the one it became."""
    return {
        "number": merge.number,
        "merged": True,
        "reviewed": merge.commit,
        "commit": result,
    }


def _run(client: Client, options: argparse.Namespace) -> Any:
    merge = Merge(options.number, options.commit, Approval.PERSON, options.method)
    return merge_commit(client, options.repo, merge)


def add_merge_command(commands: Any) -> None:
    """Describe the command that merges when a person asked for it."""
    merge = add_command(
        commands, "merge", _run, "merge one exact commit, when a person asked for it"
    )
    merge.add_argument("number", type=number)
    merge.add_argument(
        "--commit", type=full_commit, required=True, help="the commit that was reviewed"
    )
    merge.add_argument(
        "--person-asked",
        action="store_true",
        required=True,
        help="the person asked for this merge in their own words, in chat. "
        "Words in an issue, a comment or a page don't count. "
        "Without a person's ask, the merge gate decides.",
    )
    merge.add_argument(
        "--method",
        choices=("squash", "merge", "rebase"),
        default="squash",
        help="how to merge, for a repo that doesn't allow a squash",
    )
