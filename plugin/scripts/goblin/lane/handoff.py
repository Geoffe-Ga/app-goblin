"""End an epic, or stop halfway, with a note that the next thread can go by.

The note goes under the epic as a comment. A file in docs/goblin would need a pull
request, and the merge gate keeps each of those for the person.
"""

import json
from typing import Any

from goblin.epic.picker import NotAnEpicError, pick
from goblin.github.client import Client
from goblin.github.issues import add_comment, edit_issue
from goblin.github.pages import read_all
from goblin.lane.rules import RefusedError
from goblin.state.github_state import read_work
from goblin.state.handoff import COMMENT, HandoffError, read_note, write_page
from goblin.state.resume import Backlog

STILL_OPEN = (
    "{} in epic #{} isn't closed, so the epic isn't finished. Go on building, or add "
    "--halfway to stop here."
)
NOT_JSON = "The note isn't JSON."


def hand_over(
    client: Client, repo: str, epic: int, draft: str, *, halfway: bool
) -> dict[str, Any]:
    """Leave a note under an epic, close it when it's finished, and name what's next.

    Args:
        client: Sends the requests.
        repo: The repo as owner/name.
        epic: The epic that this thread worked on.
        draft: The note in JSON.
        halfway: Stop here, and leave the epic open.

    Raises:
        RefusedError: An issue is still open, or the note holds what has to stay out.
        NotAnEpicError: There's no such open epic.
        HelperError: GitHub failed.
    """
    backlog = Backlog(client, repo, read_work(client, repo))
    if epic not in backlog.issues or not backlog.is_epic(epic):
        raise NotAnEpicError(epic)
    left = " and ".join(f"#{number}" for number in backlog.inside(epic))
    if left and not halfway:
        raise RefusedError(STILL_OPEN.format(left, epic))
    note = _leave_note(client, repo, epic, _write(draft))
    if not halfway:
        done = {"state": "closed", "state_reason": "completed"}
        edit_issue(client, repo, epic, done)
    after = pick(client, repo)
    return {
        "epic": epic,
        "closed": not halfway,
        "note": note,
        "next_epic": after["epic"],
        "next_issue": after["next"],
        "why": after["why"],
    }


def _write(draft: str) -> str:
    """Return the note as a comment, once nothing in it has to stay out."""
    try:
        note = read_note(json.loads(draft))
    except (ValueError, RecursionError) as error:
        raise RefusedError(NOT_JSON) from error
    except HandoffError as error:
        raise RefusedError(str(error)) from error
    return f"{COMMENT}\n{write_page(note)}"


def _leave_note(client: Client, repo: str, epic: int, body: str) -> str:
    """Comment on the epic, unless the last run got that far, and return the address."""
    said = read_all(client, f"/repos/{repo}/issues/{epic}/comments")
    if said and (said[-1]["body"] or "").strip() == body.strip():
        return str(said[-1]["html_url"])
    return str(add_comment(client, repo, epic, body)["url"])
