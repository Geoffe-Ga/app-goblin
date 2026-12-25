"""Put every leak on one page, for one yes, with the most harmful first.

Each kind of leak says what closing it could break for people who use the app
today, and how to undo that. Without both, a yes would be a guess.
"""

import json
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass

from goblin.rescue.checks.access import ANYONE, OPEN_ACTION, OPEN_RECORD, OPEN_TABLE
from goblin.rescue.checks.keys import DOWNLOADED, IN_CODE, IN_HISTORY
from goblin.rescue.checks.packages import HOLE, MADE_UP
from goblin.rescue.checks.result import Leak, Result

NEW_KEY = (
    "Until the old key is turned off, going back means putting it in again. Turning "
    "it off can't be undone, so that comes last."
)
OLD_RULE = "Put the old rule back. Nobody's information changes."


@dataclass(frozen=True)
class Kind:
    """What everything of one kind has in common."""

    title: str
    breaks: str
    undo: str


# The order is how much harm each one can do today, the most first.
KINDS = {
    DOWNLOADED: Kind(
        "Keys that every visitor gets",
        "Whatever uses the key stops until the new one is in place. That includes "
        "phone apps that people already have. The new key has to stay on the server, "
        "so the site must ask the server for what it did by itself.",
        NEW_KEY,
    ),
    OPEN_TABLE: Kind(
        "Information that the wrong people can read",
        "A page that shows this to people who may no longer see it goes empty.",
        OLD_RULE,
    ),
    OPEN_ACTION: Kind(
        "Things that only an admin should do",
        "Anyone who does this today without being an admin can't any more. Ask who "
        "does, before it closes.",
        OLD_RULE,
    ),
    OPEN_RECORD: Kind(
        "Records that belong to someone else",
        "Someone who opens other people's records for a good reason, like a helper, "
        "loses that until they get a role that allows it.",
        OLD_RULE,
    ),
    IN_CODE: Kind(
        "Keys in the code",
        "Whatever uses the key stops until the new one is in place.",
        NEW_KEY,
    ),
    IN_HISTORY: Kind(
        "Keys in old versions of the code",
        "Nothing, if no part of the app uses the key any more. If one does, it stops "
        "until the new key is in place.",
        NEW_KEY,
    ),
    MADE_UP: Kind(
        "Packages that don't exist",
        "The part of the app that asks for the package has to do without it. It may "
        "not work today either.",
        "Put the name back in the list of packages.",
    ),
    HOLE: Kind(
        "Packages with a published hole",
        "A newer version can behave differently, above all when the first number in it "
        "changes.",
        "Go back to the version that's in use now.",
    ),
}


def rank(leaks: Iterable[Leak]) -> list[Leak]:
    """Sort leaks by the harm they can do, the most first."""
    order = list(KINDS)
    return sorted(
        leaks,
        key=lambda leak: (order.index(leak.kind), not leak.what.startswith(ANYONE)),
    )


def write_page(result: Result) -> str:
    """Write the page that the person says yes to."""
    leaks = rank(result.leaks)
    if leaks:
        things = "1 thing" if len(leaks) == 1 else f"{len(leaks)} things"
        opening = (
            f"{things} in this app can hurt it or the people in it, the most harmful "
            "first. **Nothing has been closed or changed.** A yes covers what's on "
            "this page and nothing else. To leave one out, name its number."
        )
    else:
        opening = (
            "Nothing was found in what was looked at. That doesn't show that there's "
            "nothing to find."
        )
    parts = ["# What's exposed", opening, *_write_kinds(leaks)]
    if result.unsure:
        parts += [
            "## Not settled",
            "A yes doesn't cover these. Some need an answer, and some couldn't be "
            "checked.",
            "\n".join(f"- {words}" for words in result.unsure),
        ]
    return "\n\n".join(parts) + "\n"


def _write_kinds(leaks: list[Leak]) -> Iterator[str]:
    """Write one part for each kind, and number the leaks through all of them."""
    for name, kind in KINDS.items():
        lines = [
            f"{number}. {leak.what} Where: {leak.where}."
            for number, leak in enumerate(leaks, 1)
            if leak.kind == name
        ]
        if lines:
            yield f"## {kind.title}"
            yield "\n".join(lines)
            yield f"**What closing this could break today:** {kind.breaks}"
            yield f"**How to undo it:** {kind.undo}"


def write_data(result: Result) -> str:
    """Return the same facts as data, for the report and the repair."""
    held = asdict(result) | {"leaks": [asdict(leak) for leak in rank(result.leaks)]}
    return json.dumps(held, indent=2) + "\n"
