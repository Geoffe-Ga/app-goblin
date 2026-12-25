"""Close one leak at a time, and believe it only when the same check says so.

Whoever fixes the app writes the change. This looks at it before and after: the
backup is whole, the app still does what it did, the leak is gone, nothing that the
person left out went with it, and there's a way back.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from goblin.rescue.checks.access import (
    ANY_MEMBER,
    ANYONE,
    OPEN_ACTION,
    OPEN_RECORD,
    OPEN_TABLE,
)
from goblin.rescue.checks.leaks import KINDS
from goblin.rescue.checks.packages import HOLE, MADE_UP, check_packages
from goblin.rescue.checks.result import Leak, Result
from goblin.rescue.files import Place, read_app
from goblin.rescue.parts import draw_map
from goblin.rescue.repair import ledger
from goblin.rescue.repair.add_checks import refuse_main
from goblin.rescue.repair.behavior import HOME, check, record, save_holes, try_doors
from goblin.rescue.repair.keys import KEY_KINDS
from goblin.rescue.repair.ledger import LedgerError
from goblin.rescue.repair.replay import RECORD
from goblin.safety.registries import Fetch
from goblin.safety.secrets import git

DOORS = (OPEN_TABLE, OPEN_RECORD, OPEN_ACTION)
HOW = {
    OPEN_TABLE: (
        "Let the server decide who may list this, and never the page. Turn strangers "
        "away first, then give each person only what's theirs. With Supabase or "
        "Firebase, that's a rule on the table itself."
    ),
    OPEN_RECORD: (
        "Before the server sends a record, compare its owner with the person who's "
        "signed in. Answer as if the record didn't exist, so that nobody can find out "
        "which ones do."
    ),
    OPEN_ACTION: (
        "On the server, look up whether the person is an admin before anything "
        "changes. Hiding the button isn't enough."
    ),
    MADE_UP: (
        "Take the name out of the list of packages, and out of the code that asks for "
        "it. Install nothing before that. If another package was meant, the person "
        "says which."
    ),
    HOLE: (
        "Move to the version that closes it, and change nothing else. If the first "
        "number in it changes, read what its authors say about that first."
    ),
}
# What each kind of leak calls the thing that's open.
SUBJECTS = {
    OPEN_TABLE: re.compile(r"read the (.+?) table\. It gave "),
    MADE_UP: re.compile(r"has no package called (.+)\. Anyone could"),
    HOLE: re.compile(r"(\S+) \S+ has (?:a|\d+) published hole"),
}
# A revert brings back the code, and not what already ran somewhere else.
OUTSIDE_THE_CODE = re.compile(
    r"(?:.*/)?(?:.+\.(?:sql|rules|prisma)|(?:.+\.)?rules\.json"
    r"|migrat(?:e|ions?)/.+|versions/.+\.py|supabase/.+)",
    re.IGNORECASE,
)

IS_A_KEY = "Number {0} is a key, so replace it with: key {0}."
ANOTHER_FIRST = "Number {} is begun and not finished. Finish it first, or drop it."
NOT_BEGUN = "Number {} isn't begun. Run begin first, before the change."
UNSAVED = (
    "{} isn't committed. Commit it, put it away, or let git ignore it when running the "
    "app made it."
)
MOVED = "This branch doesn't hold the place where number {} began. Go back to it."
NO_CHANGE = "Nothing was committed since number {} began."
TOUCHED = f"The change also edits {HOME / RECORD}. Put that back, so it still counts."
SAY_HOW = (
    "This changes something outside the code: {}. Reverting the pull request doesn't "
    "bring that back, so say how to undo it there, with --undo."
)
STILL_OPEN = "It's still open: {}"
NOT_CLEAR = "It isn't clear whether it's closed: {}"
NOT_TRIED = "The plan doesn't try it"
NOT_ASKED = "couldn't be asked"
NO_VERSION = "No exact version is written down for"
LEFT_OUT_TOO = (
    "The change closes number {} too, and the person left that out. Take it out of "
    "the change, or ask about it by itself."
)
DIFFERENT = "The app does something else than before, so stop here:"
IS_CLOSED = (
    "Number {} is closed. The check that found it doesn't find it any more, and the "
    "app does what it did before."
)
LOCKED = f"The lock is a test now, in {HOME}. Commit that with the change."
REVERT = "Revert the pull request, or the commits from {} to {}."
UNDO_LINE = "**How to undo it:** {}"
DROPPED = (
    "Number {} is open, as it was. Its change is still on this branch, so go on from "
    "the main branch."
)
UNDER_WAY, START, END, UNDO, CLOSED = "under_way", "start", "end", "undo", "closed"
WEAKER = (
    "Strangers are out. This is still true, so ask the person whether it's meant: {}"
)


@dataclass(frozen=True)
class Change:
    """What was committed for one leak, and how to take it back."""

    start: str
    end: str
    undo: str


@dataclass(frozen=True)
class Job:
    """One leak to close, and where everything is."""

    app: Path
    folder: Path
    number: int
    # What to try on a copy, and how to undo what a revert doesn't bring back.
    plan: str = ""
    undo: str = ""


def explain(number: int, leak: Leak) -> str:
    """Say how to close a leak, what that could break and how to undo it.

    Raises:
        LedgerError: It's a key, which has an order of its own.
    """
    if leak.kind in KEY_KINDS:
        raise LedgerError(IS_A_KEY.format(number))
    kind = KINDS[leak.kind]
    return "\n\n".join(
        [
            f"Number {number}: {leak.what}\nWhere: {leak.where}.",
            f"{HOW[leak.kind]} Make this one change and no other, and commit it.",
            f"**What it could break:** {kind.breaks}",
            f"**How to undo it:** {kind.undo}",
        ]
    )


def find_start(app: Path) -> str:
    """Return the commit that a change begins at.

    Raises:
        LedgerError: Something isn't committed, so it would be taken for the change.
        GitError: Git can't say.
    """
    if changed := git(app, "status", "--porcelain", "-z"):
        # Two letters and a space come before each name.
        raise LedgerError(UNSAVED.format(Place(changed.split("\0")[0][3:])))
    return git(app, "rev-parse", "HEAD").strip()


def read_change(job: Job, start: str) -> Change:
    """Return what was committed for a leak since it began.

    Raises:
        LedgerError: There's no change, or no way back from it.
        GitError: Git can't say.
    """
    end = find_start(job.app)
    if git(job.app, "merge-base", start, end).strip() != start:
        raise LedgerError(MOVED.format(job.number))
    listed = git(job.app, "diff", "--name-only", "--no-renames", "-z", start, end)
    files = [name for name in listed.split("\0") if name]
    if not files:
        raise LedgerError(NO_CHANGE.format(job.number))
    if str(HOME / RECORD) in files:
        raise LedgerError(TOUCHED)
    outside = [name for name in files if OUTSIDE_THE_CODE.fullmatch(name)]
    if outside and not job.undo:
        raise LedgerError(SAY_HOW.format(", ".join(outside)))
    return Change(start, end, job.undo)


def look_again(app: Path, leak: Leak, plan: str, fetch: Fetch) -> Result:
    """Run the check that found a leak once more, on the app as it is now."""
    if leak.kind in DOORS:
        return try_doors(app, plan)
    code = read_app(app)
    return check_packages(code, draw_map(code).packages, fetch)


def judge(leak: Leak, now: Result) -> list[str]:
    """Return what to ask the person about a leak that's closed.

    Raises:
        LedgerError: It's still open, or nobody can tell.
    """
    subject = find_subject(leak)
    same = [each for each in now.leaks if find_subject(each) == subject]
    if not same:
        if doubt := _find_doubt(leak, now):
            raise LedgerError(NOT_CLEAR.format(doubt))
        return []
    if leak.what.startswith(ANYONE) and same[0].what.startswith(ANY_MEMBER):
        return [WEAKER.format(same[0].what)]
    raise LedgerError(STILL_OPEN.format(same[0].what))


def refuse_extras(left_out: Mapping[int, Leak], leak: Leak, now: Result) -> None:
    """Stop when a leak that the person left out is gone as well.

    Raises:
        LedgerError: It is, so the change does more than they agreed to.
    """
    still = {find_subject(each) for each in now.leaks}
    looked_at = DOORS if leak.kind in DOORS else (HOLE, MADE_UP)
    for number, other in left_out.items():
        if other.kind in looked_at and find_subject(other) not in still:
            raise LedgerError(LEFT_OUT_TOO.format(number))


def find_subject(leak: Leak) -> tuple[str, str]:
    """Return what a leak is about, whatever the audit says of it today."""
    pattern = SUBJECTS.get(leak.kind)
    match = pattern.search(leak.what) if pattern else None
    return leak.kind, match[1] if match else leak.where


def begin(job: Job, leak: Leak, main_branch: str) -> str:
    """Remember where the change for a leak begins, and say what to do.

    Raises:
        BehaviorError: Nobody wrote down what the app does today.
        ChecksError: This is the main branch.
        CopyError: A copy of the app didn't start.
        LedgerError: It's a key, or something else has to be settled first.
        GitError: Git can't say where this is.
        OSError: A file can't be read or written.
    """
    words = explain(job.number, leak)
    refuse_main(job.app, main_branch)
    under_way = ledger.read(job.folder).get(UNDER_WAY)
    if under_way not in {None, job.number}:
        raise LedgerError(ANOTHER_FIRST.format(under_way))
    start = find_start(job.app)
    _refuse_changes(job.app)
    ledger.write_repair(job.folder, job.number, {START: start})
    ledger.change(job.folder, **{UNDER_WAY: job.number})
    return words


def finish(job: Job, leak: Leak, fetch: Fetch) -> str:
    """Check a change, and say that its leak is closed.

    Raises:
        BehaviorError: The new lock can't be written down as a test.
        CopyError: A copy of the app didn't start.
        LedgerError: The leak isn't closed, or the change does something else too.
        PlanError: The plan can't be read.
        GitError: Git can't say what changed.
        OSError: A file can't be read or written.
    """
    held = ledger.read(job.folder)
    known = ledger.read_repair(job.folder, job.number)
    if held.get(UNDER_WAY) != job.number or START not in known:
        raise LedgerError(NOT_BEGUN.format(job.number))
    change = read_change(job, known[START])
    _refuse_changes(job.app)
    now = look_again(job.app, leak, job.plan, fetch)
    notes = judge(leak, now)
    left_out = {
        number: ledger.find_leak(job.folder, number) for number in held[ledger.LEFT_OUT]
    }
    refuse_extras(left_out, leak, now)
    if leak.kind in DOORS:
        save_holes(job.folder, record(job.app, job.plan))
        notes.append(LOCKED)
    done = {START: change.start, END: change.end, UNDO: change.undo, CLOSED: True}
    ledger.write_repair(job.folder, job.number, done)
    ledger.change(job.folder, **{UNDER_WAY: None})
    way_back = REVERT.format(change.start[:7], change.end[:7])
    undo = f"{way_back} {change.undo}".strip()
    return "\n\n".join([IS_CLOSED.format(job.number), *notes, UNDO_LINE.format(undo)])


def drop(folder: Path, number: int) -> str:
    """Forget that a leak was begun, so that another can be.

    Raises:
        LedgerError: It isn't under way.
        OSError: A file can't be read or written.
    """
    if ledger.read(folder).get(UNDER_WAY) != number:
        raise LedgerError(NOT_BEGUN.format(number))
    ledger.write_repair(folder, number, {})
    ledger.change(folder, **{UNDER_WAY: None})
    return DROPPED.format(number)


def _refuse_changes(app: Path) -> None:
    """Stop when the app does something else than before."""
    if changes := check(app):
        raise LedgerError("\n- ".join([DIFFERENT, *changes]))


def _find_doubt(leak: Leak, now: Result) -> str | None:
    """Say why nobody can tell that a leak is gone, if that's so."""
    kind, subject = leak.kind, find_subject(leak)[1]
    if kind not in DOORS:
        return next((each for each in now.unsure if _hides(each, subject)), None)
    name = f"The {subject} table:" if kind == OPEN_TABLE else f"{subject}:"
    if any(line.startswith(name) for line in now.fine):
        return None
    return next((line for line in now.unsure if line.startswith(name)), NOT_TRIED)


def _hides(line: str, package: str) -> bool:
    """Say whether a gap in the check could hide what's wrong with a package."""
    return NOT_ASKED in line or (line.startswith(NO_VERSION) and package in line)
