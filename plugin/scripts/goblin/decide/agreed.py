"""Take the person's answers as their yes to the decisions.

Whoever answers a sheet has said what they want, so nobody asks them to agree to
the same picks again. A yes can't cover what they never saw, though. So it only
counts when the rest of DECISIONS.md is something they were shown, or said yes to.
"""

from pathlib import Path

from goblin.approvals.source import Yes
from goblin.approvals.store import ask, record, was_shown
from goblin.decide.page import TITLE, drop_part, read_page

STEP = "decisions"
ON_RECORD = "This message is on record as their yes to DECISIONS.md."
NO_YES = "No yes to the decisions is on record"
NOT_NAMED = (
    f"{NO_YES}. If they answered in their own message in this chat, name it with "
    "--message and --from."
)
NOTHING_PICKED = f"{NO_YES}, because they haven't picked anything."
MORE_THERE = (
    f"{NO_YES}, because DECISIONS.md holds more than they answered here, and nothing "
    "shows that they saw it. Show them the whole page, and get their yes with "
    "approvals.py."
)


def has_seen_the_rest(app: Path, sheet_id: str | None = None) -> bool:
    """Say whether the person knows what DECISIONS.md holds already.

    Args:
        app: The app's folder.
        sheet_id: The sheet they answered in full, so its old answers don't count.

    Raises:
        ApprovalError: The state file is damaged.
        OSError: A file can't be read.
    """
    page = read_page(app)
    rest = drop_part(page, f"sheet {sheet_id}") if sheet_id else page
    return was_shown(app, STEP) or rest.strip() == TITLE.strip()


def keep_yes(app: Path, yes: Yes | None, *, seen: bool, picked: bool) -> str:
    """Record the yes if it covers the page as it is now, and say what was done."""
    if yes is None:
        return NOT_NAMED
    if not picked:
        return NOTHING_PICKED
    if not seen:
        return MORE_THERE
    ask(app, STEP)
    record(app, STEP, yes)
    return ON_RECORD
