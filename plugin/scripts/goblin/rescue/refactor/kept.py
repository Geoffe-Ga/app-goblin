"""Say whether a clean-up kept the tests of what the app does today.

A clean-up that has to change a test did more than clean up, or the test watched the
wrong thing. Which one it is, only the person can say. So tests may be added, and one
that's changed or taken out waits for them.
"""

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.rescue.files import Place
from goblin.rescue.repair import replay
from goblin.rescue.repair.behavior import CHECK, HOME, BehaviorError, check, read_record
from goblin.rescue.repair.replay import RECORD
from goblin.safety.secrets import GitError, git

VISITS, SCRIPT = f"{HOME}/{RECORD}", f"{HOME}/{CHECK}"
# The files that a test tool runs, in the ways that people name them.
TESTS = re.compile(
    r"(?:.*/)?(?:tests?|__tests__|__snapshots__|spec|e2e|cypress)/.*"
    r"|(?:.*/)?(?:test_[^/]*|[^/]*_test|conftest)\.\w+"
    r"|(?:.*/)?[^/]*\.(?:test|spec|cy)\.\w+",
    re.IGNORECASE,
)

NO_START = (
    "Nothing in {} watches the app on {}. Write down what it does there first, before "
    "any clean-up."
)
SETUP = f"How a copy of the app starts, or who the made-up people are, in {VISITS}"
GONE = "{}, which was taken out or moved behind a later one"
OTHER_ANSWER = "{}, which has another answer now"
TAKEN_OUT = "{}, which was taken out"
LOST = "{}, which lost lines that were there before"
TOUCHED = "This changes tests of what the app does today, so it waits for the person:"
ASK = (
    "Put these back if they changed by mistake. If not, ask the person whether the app "
    "is meant to work differently, and say what would be different for the people who "
    "use it."
)
DIFFERENT = "The app does something else than before, so this isn't only a clean-up:"
SAME = "The app does what it did before, and every test from before is still there."


@dataclass(frozen=True)
class Kept:
    """What a clean-up did to the tests, and to the app."""

    # Each test that was there before and isn't the same now.
    touched: list[str]
    # What the app does differently.
    changes: list[str]
    # How many more visits there are.
    added: int


def look(app: Path, main_branch: str) -> Kept:
    """Compare a branch with the place where it left the main branch.

    Args:
        app: A clone of the app's repo, on the branch with the clean-up.
        main_branch: The branch that people use.

    Raises:
        BehaviorError: Nothing watches the app, or a copy would open something real.
        CopyError: A copy of the app didn't start.
        GitError: Git can't say where the branch began.
        OSError: A file can't be read.
    """
    base = find_base(app, main_branch)
    try:
        before = json.loads(git(app, "show", f"{base}:./{VISITS}"))
    except (GitError, ValueError) as error:
        raise BehaviorError(NO_START.format(HOME, main_branch)) from error
    now = read_record(app) or {"visits": []}
    touched = [*compare_visits(before, now), *_find_touched(app, base)]
    # Without a visit there's nothing to repeat, and what was taken out says it all.
    changes = check(app) if now["visits"] or not touched else []
    return Kept(
        touched,
        changes,
        len(now["visits"]) - len(before["visits"]),
    )


def find_base(app: Path, main_branch: str) -> str:
    """Return the commit where this branch left the main one.

    What GitHub has comes first, because the copy here may be behind.

    Raises:
        GitError: Neither one is there.
    """
    try:
        return git(app, "merge-base", "HEAD", f"origin/{main_branch}").strip()
    except GitError:
        return git(app, "merge-base", "HEAD", main_branch).strip()


def compare_visits(before: Mapping[str, Any], now: Mapping[str, Any]) -> Iterator[str]:
    """Name each visit from before that isn't there in the same way and order.

    The merge gate asks the same about what's on GitHub.
    """
    if not _starts_the_same(before, now):
        yield SETUP
    visits = now["visits"]
    names = [_name(visit) for visit in visits]
    start = 0
    for visit in before["visits"]:
        name = _name(visit)
        if name not in names[start:]:
            yield GONE.format(Place(name))
            continue
        place = names.index(name, start)
        start = place + 1
        if visits[place]["gets"] != visit["gets"]:
            yield OTHER_ANSWER.format(Place(name))


def _starts_the_same(before: Mapping[str, Any], now: Mapping[str, Any]) -> bool:
    """Say whether the copy starts as it did, with the same people in it or more."""
    people = now.get("accounts", {})
    return all(
        now.get(part) == before.get(part) for part in ("start", "everyone")
    ) and (
        all(people.get(who) == held for who, held in before.get("accounts", {}).items())
    )


def _name(visit: Mapping[str, Any]) -> str:
    """Return who asks for what."""
    return f"{visit['who']}: {visit['request']}"


def _find_touched(app: Path, base: str) -> Iterator[str]:
    """Name each test file that lost a line, committed or not."""
    compare = ("diff", "--no-renames", "--relative", "-z")
    gone = git(app, *compare, "--name-only", "--diff-filter=D", base).split("\0")
    for entry in filter(None, git(app, *compare, "--numstat", base).split("\0")):
        _, lost, name = entry.split("\t", 2)
        if name == VISITS or not TESTS.fullmatch(name):
            continue
        if name in gone:
            yield TAKEN_OUT.format(Place(name))
            continue
        if lost == "0":
            continue
        # A newer App Goblin brings a newer script for the visits.
        if name != SCRIPT or not _is_ours(app / name):
            yield LOST.format(Place(name))


def _is_ours(path: Path) -> bool:
    """Say whether this is the script for the visits, just as App Goblin writes it."""
    return path.is_file() and path.read_bytes() == Path(replay.__file__).read_bytes()


def describe(found: Kept) -> str:
    """Say in words what to do next."""
    if found.touched:
        return "\n- ".join([TOUCHED, *found.touched]) + f"\n\n{ASK}"
    if found.changes:
        return "\n- ".join([DIFFERENT, *found.changes])
    more = f" The tests have {found.added} more than before." if found.added else ""
    return f"{SAME}{more}"
