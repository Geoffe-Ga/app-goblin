"""Open the lane's pull request, and merge it through the gate."""

from typing import Any

from goblin.gate.decide import decide, find_pull
from goblin.gate.parts import YES
from goblin.gate.verdict_rule import file_suggestions
from goblin.github.client import Client
from goblin.github.merge import Approval, Merge, merge_commit
from goblin.github.pulls import open_pull
from goblin.lane.rules import RefusedError, closes, refuse_second
from goblin.state.github_state import read_work
from goblin.state.resume import Backlog
from goblin.status.pause import read_pause

VERDICT = 3
PAUSED = "The app is paused, so nothing new starts. The branch stays as it is."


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
        RefusedError: The app is paused, another one is open, or this issue can't be
            built now.
        HelperError: GitHub failed.
    """
    if read_pause(client, repo):
        raise RefusedError(PAUSED)
    refuse_second(client, repo, content["head"])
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
