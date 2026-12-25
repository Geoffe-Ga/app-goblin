"""Open the lane's pull request, and merge it through the gate."""

from typing import Any

from goblin.gate.decide import decide, find_pull
from goblin.gate.parts import YES
from goblin.gate.rules import CLOSES, NOT_SAID
from goblin.gate.verdict_rule import file_suggestions
from goblin.github.client import Client, HelperError
from goblin.github.issues import is_trusted
from goblin.github.merge import Approval, Merge, merge_commit
from goblin.github.pages import read_all
from goblin.github.pulls import describe, open_pull
from goblin.state.github_state import read_work
from goblin.state.resume import Backlog
from goblin.status.pause import read_pause

VERDICT = 3
PAUSED = "The app is paused, so nothing new starts. The branch stays as it is."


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


def open_for(
    client: Client, repo: str, issue: int, content: dict[str, Any]
) -> dict[str, Any]:
    """Open the pull request for one issue, or return the one its branch has.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        issue: The issue it builds. It closes this one and no other.
        content: The title, body and head, as GitHub names them.

    Raises:
        RefusedError: The app is paused, or this issue can't be built now.
        HelperError: GitHub failed.
    """
    if read_pause(client, repo):
        raise RefusedError(PAUSED)
    backlog = Backlog(client, repo, read_work(client, repo))
    if issue not in backlog.issues or backlog.is_epic(issue):
        raise RefusedError(
            f"#{issue} isn't an open issue that somebody here agreed to."
        )
    if why := backlog.why_not(issue):
        raise RefusedError(f"#{issue} can't be built yet. {why}")
    if closes(content, repo) != {issue}:
        raise RefusedError(
            f'Write "Closes #{issue}" in its text, and name no other issue that way.'
        )
    return open_pull(client, repo, content | {"base": None, "draft": False})


def merge_through_gate(client: Client, repo: str, number: int) -> dict[str, Any]:
    """Merge the commit that the gate said yes to, and nothing pushed since.

    What the review suggests is filed first, once nothing else is in the way.

    Raises:
        RefusedError: The gate said no.
        HelperError: GitHub failed, or refused the merge.
    """
    answer = decide(client, repo, number)
    filed: list[int] = []
    if [rule["rule"] for rule in _refusals(answer)] == [VERDICT]:
        filed = file_suggestions(client, find_pull(client, repo, number))
        answer = decide(client, repo, number)
    if refusals := _refusals(answer):
        reasons = " ".join(rule["reason"] for rule in refusals)
        raise RefusedError(f"Not merged. {reasons}")
    merge = Merge(number, answer["commit"], Approval.GATE)
    return merge_commit(client, repo, merge) | {"filed": filed}


def _refusals(answer: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the rules that didn't say yes."""
    return [rule for rule in answer["rules"] if rule["answer"] != YES]
