"""Remember which leaks the person agreed to close, and how far each one is.

The person's own message is the yes. This only keeps the numbers that it left out,
and each command asks again for that message, so a note can't stand in for it.
Turning an old key off can't be undone, so that takes a page and a yes of its own.
"""

import json
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, TextIO

from goblin.approvals.source import ApprovalError
from goblin.approvals.store import ask, check
from goblin.rescue.checks.report import DAMAGED as DAMAGED_LIST
from goblin.rescue.checks.result import Leak
from goblin.state.look import PLANNING_FOLDER

LEDGER = "repairs.json"
DRAFT = f"{LEDGER}.new"
STEP, PAGE = "leaks", "LEAKS.md"
LEFT_OUT, LEAKS = "left_out", "leaks"
OLD_KEY, OLD_KEY_PAGE = "old-key", "OLD_KEY_{}.md"
DONE, TURNED_OFF = "done", "turned_off_after"

NOT_ON_LIST = "There's no number {} on the list of leaks."
NOT_AGREED = "Say first which leaks the yes covers, with agree."
WAITS = (
    "The person left number {} out, so it waits. Ask about it by itself, and run agree "
    "again with their answer."
)
USED_BEFORE = (
    "That message said yes to something else. Turning this key off can't be undone, so "
    "ask about it by itself, and give the id of that answer."
)
DAMAGED = f"{LEDGER} is damaged. Delete it and run agree again."
BUSY = (
    "Another repair command is writing its notes right now, so try again. If none is "
    f"running, delete {DRAFT} first."
)


class LedgerError(Exception):
    """This leak can't be closed now. The message says why."""


def agree(folder: Path, message: str, left_out: Iterable[int]) -> str:
    """Keep which leaks a yes covers, and return them in words.

    Args:
        folder: Where the app's plan waits.
        message: The person's yes, which the caller read in chat.
        left_out: The numbers that the yes left out.

    Raises:
        ApprovalError: The yes doesn't count, or the list changed after it.
        LedgerError: A number isn't on the list.
        OSError: A file can't be read or written.
    """
    check(folder, STEP, message, [PAGE])
    numbers = range(1, len(read_leaks(folder)) + 1)
    out = sorted({*left_out})
    if unknown := [number for number in out if number not in numbers]:
        raise LedgerError(NOT_ON_LIST.format(unknown[0]))
    change(folder, **{LEFT_OUT: out})
    covered = ", ".join(str(number) for number in numbers if number not in out)
    waiting = f" These wait: {', '.join(map(str, out))}." if out else ""
    return f"The yes covers {covered or 'nothing'}.{waiting}"


def find_agreed(folder: Path, number: int, message: str) -> Leak:
    """Return a leak that the person agreed to close.

    Raises:
        ApprovalError: The yes doesn't count, or the list changed after it.
        LedgerError: The yes doesn't cover this one.
        OSError: A file can't be read.
    """
    check(folder, STEP, message, [PAGE])
    leak = find_leak(folder, number)
    out = read(folder).get(LEFT_OUT)
    if not isinstance(out, list):
        raise LedgerError(NOT_AGREED)
    if number in out:
        raise LedgerError(WAITS.format(number))
    return leak


def show_old_key(folder: Path, number: int, words: str) -> None:
    """Keep what the person is about to read before an old key is turned off.

    Raises:
        ApprovalError: The file that keeps each yes is damaged.
        OSError: The page can't be written.
    """
    ask(folder, OLD_KEY, [_write_page(folder, number, words)])


def check_old_key(folder: Path, number: int, words: str, message: str) -> None:
    """Stop unless the person said yes to turning this one key off.

    Args:
        folder: Where the app's plan waits.
        number: The key's number on the list.
        words: What the page says now. The yes has to cover exactly that.
        message: Their answer, which the caller read in chat.

    Raises:
        ApprovalError: Nobody asked, or the yes doesn't cover this key as it is now.
        LedgerError: The same message said yes to something else.
        OSError: A file can't be read or written.
    """
    check(folder, OLD_KEY, message, [_write_page(folder, number, words)])
    others = {
        repair.get(TURNED_OFF)
        for other, repair in read_repairs(folder).items()
        if other != str(number)
    }
    if message in others or _is_list_yes(folder, message):
        raise LedgerError(USED_BEFORE)


def find_leak(folder: Path, number: int) -> Leak:
    """Return one leak by its number on the list.

    Raises:
        LedgerError: It isn't on the list.
        OSError: The list can't be read.
    """
    leaks = read_leaks(folder)
    if number not in range(1, len(leaks) + 1):
        raise LedgerError(NOT_ON_LIST.format(number))
    return leaks[number - 1]


def read_leaks(folder: Path) -> list[Leak]:
    """Return every leak in the order of the list.

    Raises:
        LedgerError: The audit's file is damaged.
        OSError: It can't be read.
    """
    held = (folder / PLANNING_FOLDER / "audit.json").read_text(encoding="utf-8")
    try:
        return [Leak(**leak) for leak in json.loads(held)["leaks"]]
    except (ValueError, KeyError, TypeError) as error:
        raise LedgerError(DAMAGED_LIST) from error


def read(folder: Path) -> dict[str, Any]:
    """Return what's known about the repairs. It's empty before the first one.

    Raises:
        LedgerError: The file is damaged.
        OSError: It can't be read.
    """
    try:
        held = json.loads((folder / PLANNING_FOLDER / LEDGER).read_bytes())
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError) as error:
        raise LedgerError(DAMAGED) from error
    if not isinstance(held, dict):
        raise LedgerError(DAMAGED)
    repairs = held.get(LEAKS, {})
    if not isinstance(repairs, dict) or not all(map(_is_whole, repairs.values())):
        raise LedgerError(DAMAGED)
    return held


def read_repair(folder: Path, number: int) -> dict[str, Any]:
    """Return how far one leak is.

    Raises:
        LedgerError: The file is damaged.
        OSError: It can't be read.
    """
    return read_repairs(folder).get(str(number), {})


def read_repairs(folder: Path) -> dict[str, dict[str, Any]]:
    """Return how far each leak is, by its number.

    Raises:
        LedgerError: The file is damaged.
        OSError: It can't be read.
    """
    held: dict[str, dict[str, Any]] = read(folder).get(LEAKS, {})
    return held


def write_repair(folder: Path, number: int, repair: dict[str, Any]) -> None:
    """Keep how far one leak is.

    Raises:
        LedgerError: The file is damaged.
        OSError: It can't be read or written.
    """

    def note(held: dict[str, Any]) -> dict[str, Any]:
        return {LEAKS: held.get(LEAKS, {}) | {str(number): repair}}

    _rewrite(folder, note)


def change(folder: Path, **facts: Any) -> None:
    """Add facts to the file, or replace them.

    Raises:
        LedgerError: The file is damaged, or another command is writing it.
        OSError: It can't be read or written.
    """
    _rewrite(folder, lambda _: facts)


def _rewrite(folder: Path, edit: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
    """Change the file in one move, while no other command does.

    The new file is made before the old one is read. Only one command can make it, so
    nothing that another one noted gets lost.
    """
    path = folder / PLANNING_FOLDER / LEDGER
    draft = path.with_name(DRAFT)
    new = _claim(draft)
    try:
        with new:
            held = read(folder)
            new.write(json.dumps(held | edit(held), indent=2, sort_keys=True) + "\n")
    except BaseException:
        draft.unlink()
        raise
    draft.replace(path)


def _is_whole(repair: object) -> bool:
    """Say whether the notes about one leak are the kind that this file writes."""
    return isinstance(repair, dict) and isinstance(repair.get(DONE, []), list)


def _claim(draft: Path) -> TextIO:
    """Make the file that says that this command is writing."""
    try:
        return draft.open("x", encoding="utf-8")
    except FileExistsError as error:
        raise LedgerError(BUSY) from error


def _write_page(folder: Path, number: int, words: str) -> str:
    """Write what the person reads about one old key, and return the page's name."""
    name = OLD_KEY_PAGE.format(number)
    _write(folder, name, words)
    return name


def _write(folder: Path, name: str, held: str) -> None:
    """Replace a file in one move, so a cut-off write can't damage it."""
    draft = folder / PLANNING_FOLDER / f"{name}.new"
    draft.write_text(held, encoding="utf-8")
    draft.replace(draft.with_name(name))


def _is_list_yes(folder: Path, message: str) -> bool:
    """Say whether a message is the yes to the whole list."""
    try:
        check(folder, STEP, message)
    except ApprovalError:
        return False
    return True
