"""Open the lane's pull request, and merge it through the gate."""

from pathlib import Path
from typing import Any

from goblin.gate.decide import decide, find_pull
from goblin.gate.parts import YES
from goblin.gate.verdict_rule import file_suggestions
from goblin.github.client import Client
from goblin.github.merge import Approval, Merge, merge_commit
from goblin.github.pulls import open_pull, read_pull, set_draft
from goblin.lane.checkpoint import clear_save
from goblin.lane.intake import refuse_unapproved
from goblin.lane.rules import RefusedError, branch_of, closes, refuse_unbuildable

VERDICT = 3


def open_for(
    client: Client, repo: str, issue: int, content: dict[str, str]
) -> dict[str, Any]:
    """Open the pull request for one issue, or return the one its branch has.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        issue: The issue it builds. It closes this one and no other.
        content: The title and body of the pull request.

    Raises:
        RefusedError: The app is paused, another one is open, or this issue can't be
            built now.
        HelperError: GitHub failed.
    """
    refuse_unbuildable(client, repo, issue)
    if closes(content, repo) != {issue}:
        raise RefusedError(
            f'Write "Closes #{issue}" in its text, and name no other issue that way.'
        )
    fixed = {"head": branch_of(issue), "base": None, "draft": False}
    opened = open_pull(client, repo, content | fixed)
    if opened["draft"]:
        # The person took the label off by hand, so its work goes on.
        opened |= set_draft(client, repo, opened["number"], draft=False)
    return opened


def merge_through_gate(
    client: Client, repo: str, number: int, clone: Path, message: str | None
) -> dict[str, Any]:
    """Merge the commit that the gate said yes to, and nothing pushed since.

    What the review suggests is filed first, once nothing else is in the way.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        number: The number of the pull request.
        clone: A clone of the repo.
        message: The person's yes to the epic, which the caller read in chat.

    Raises:
        RefusedError: The gate said no, or the yes doesn't cover the issue as it is.
        HelperError: GitHub failed, or refused the merge.
    """
    pull = read_pull(client, repo, number)
    for issue in sorted(closes(pull, repo)):
        refuse_unapproved(client, repo, clone, issue, message)
    answer = decide(client, repo, number, message=message)
    filed: list[int] = []
    if [rule["rule"] for rule in _refusals(answer)] == [VERDICT]:
        filed = file_suggestions(client, find_pull(client, repo, number))
        answer = decide(client, repo, number, message=message)
    if refusals := _refusals(answer):
        reasons = " ".join(rule["reason"] for rule in refusals)
        raise RefusedError(f"Not merged. {reasons}")
    merge = Merge(number, answer["commit"], Approval.GATE)
    merged = merge_commit(client, repo, merge)
    left = [clear_save(clone, issue) for issue in sorted(closes(pull, repo))]
    return merged | {"filed": filed, "left": [*filter(None, left)]}


def _refusals(answer: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the rules that didn't say yes."""
    return [rule for rule in answer["rules"] if rule["answer"] != YES]
