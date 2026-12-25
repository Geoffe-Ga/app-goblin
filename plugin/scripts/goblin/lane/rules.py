"""Keep the lane to one open pull request, so each change is built on the last."""

from typing import Any

from goblin.gate.rules import CLOSES, NOT_SAID
from goblin.github.client import Client, HelperError
from goblin.github.issues import is_trusted
from goblin.github.pages import read_all
from goblin.github.pulls import describe


class RefusedError(HelperError):
    """The lane stops here, and the message says why."""

    exit_code = 4


def closes(pull: Any, repo: str) -> set[int]:
    """Return the issues in this repo that GitHub closes when a text merges."""
    said = NOT_SAID.sub(" ", f"{pull['title']}\n{pull['body'] or ''}")
    return {
        int(named["number"])
        for named in CLOSES.finditer(said)
        if (named["repo"] or repo).lower() == repo.lower()
    }


def find_builds(client: Client, repo: str) -> list[dict[str, Any]]:
    """Return the open pull requests that build an issue, the oldest first.

    A draft is parked. A stranger's, or one from a copy of the repo, isn't the lane's.
    """
    found: list[dict[str, Any]] = [
        describe(pull) | {"closes": sorted(closes(pull, repo))}
        for pull in read_all(client, f"/repos/{repo}/pulls", state="open")
        if is_trusted(pull) and closes(pull, repo)
    ]
    ours = (
        pull
        for pull in found
        if not pull["draft"] and (pull["from"] or "").lower() == repo.lower()
    )
    return sorted(ours, key=lambda pull: int(pull["number"]))


def refuse_second(client: Client, repo: str, branch: str) -> None:
    """Stop when another branch has the one pull request that may be open.

    Raises:
        RefusedError: It names the open one, and the issue it builds.
        HelperError: GitHub failed, so nobody knows whether one is open.
    """
    others = [pull for pull in find_builds(client, repo) if pull["branch"] != branch]
    if others:
        number, issue = others[0]["number"], others[0]["closes"][0]
        raise RefusedError(
            f"Pull request #{number} is open and builds #{issue}. Only one is built at "
            "a time, so finish that one first."
        )
