"""Keep the lane to one open pull request, so each change is built on the last."""

from typing import Any

from goblin.gate.rules import CLOSES, NOT_SAID
from goblin.github.client import Client, HelperError
from goblin.github.issues import is_trusted
from goblin.github.pages import read_all
from goblin.github.pulls import describe
from goblin.state.github_state import read_work
from goblin.state.resume import Backlog
from goblin.status.pause import read_pause

PAUSED = "The app is paused, so nothing new starts. A branch keeps its work."


class RefusedError(HelperError):
    """The lane stops here, and the message says why."""

    exit_code = 4


def branch_of(issue: int) -> str:
    """Return the name of the branch that builds an issue."""
    return f"lane/{issue}"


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


def refuse_unbuildable(client: Client, repo: str, issue: int) -> None:
    """Stop before an issue is built that can't be, or not now.

    What has a pull request already gets finished, even in a paused app.

    Raises:
        RefusedError: Another one is open, the app is paused, or the issue isn't open
            work that somebody agreed to and that waits for nothing.
        HelperError: GitHub failed, so nobody knows.
    """
    builds = find_builds(client, repo)
    others = [pull for pull in builds if pull["branch"] != branch_of(issue)]
    if others:
        number, built = others[0]["number"], others[0]["closes"][0]
        raise RefusedError(
            f"Pull request #{number} is open and builds #{built}. Only one is built at "
            "a time, so finish that one first."
        )
    if not builds and read_pause(client, repo):
        raise RefusedError(PAUSED)
    backlog = Backlog(client, repo, read_work(client, repo))
    if issue not in backlog.issues or backlog.is_epic(issue):
        raise RefusedError(
            f"#{issue} isn't an open issue that somebody here agreed to."
        )
    if why := backlog.why_not(issue):
        raise RefusedError(f"#{issue} can't be built yet. {why}")
