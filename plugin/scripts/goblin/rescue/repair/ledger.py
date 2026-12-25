"""Remember which leaks the person agreed to close, and how far each one is.

The person's own message is the yes. This only keeps the numbers that it left out,
and each command asks again for that message, so a note can't stand in for it.
"""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from goblin.approvals.store import check
from goblin.rescue.checks.report import DAMAGED as DAMAGED_LIST
from goblin.rescue.checks.result import Leak
from goblin.state.look import PLANNING_FOLDER

LEDGER = "repairs.json"
STEP, PAGE = "leaks", "LEAKS.md"
LEFT_OUT, LEAKS = "left_out", "leaks"

NOT_ON_LIST = "There's no number {} on the list of leaks."
NOT_AGREED = "Say first which leaks the yes covers, with agree."
WAITS = (
    "The person left number {} out, so it waits. Ask about it by itself, and run agree "
    "again with their answer."
)
DAMAGED = f"{LEDGER} is damaged. Delete it and run agree again."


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
    if not isinstance(held, dict) or not isinstance(held.get(LEAKS, {}), dict):
        raise LedgerError(DAMAGED)
    return held


def read_repair(folder: Path, number: int) -> dict[str, Any]:
    """Return how far one leak is.

    Raises:
        LedgerError: The file is damaged.
        OSError: It can't be read.
    """
    held = read(folder).get(LEAKS, {}).get(str(number), {})
    if not isinstance(held, dict):
        raise LedgerError(DAMAGED)
    return held


def write_repair(folder: Path, number: int, repair: dict[str, Any]) -> None:
    """Keep how far one leak is.

    Raises:
        LedgerError: The file is damaged.
        OSError: It can't be read or written.
    """
    change(folder, **{LEAKS: read(folder).get(LEAKS, {}) | {str(number): repair}})


def change(folder: Path, **facts: Any) -> None:
    """Add facts to the file, or replace them, in one move."""
    path = folder / PLANNING_FOLDER / LEDGER
    held = json.dumps(read(folder) | facts, indent=2, sort_keys=True) + "\n"
    draft = path.with_name(f"{LEDGER}.new")
    draft.write_text(held, encoding="utf-8")
    draft.replace(path)
