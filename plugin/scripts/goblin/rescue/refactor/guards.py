"""Find out which written-down visits would notice if a function broke.

Reading the code can only guess. So a copy of the app gets the function broken on
purpose, and the visits are made there. The ones that come out differently go through
it. The app's own files are never touched.
"""

import ast
import shutil
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any

from goblin.rescue.refactor.measure import PYTHON, Function
from goblin.rescue.refactor.uses import SCRIPTS
from goblin.rescue.repair.behavior import BehaviorError, check, read_record
from goblin.rescue.repair.replay import (
    CopyError,
    Start,
    ask,
    compare,
    headers_of,
    watch_copy,
)

# What breaks a function in each language that starts from its own text.
BREAKS = {
    PYTHON: 'raise RuntimeError("broken on purpose")',
    ".php": 'throw new Exception("broken on purpose");',
    **dict.fromkeys(SCRIPTS, 'throw new Error("broken on purpose");'),
}
# A copy that's going down gets this long to be gone.
SETTLE_SECONDS = 2.0
CHANGED = (
    "The app does something else than what was written down, so nobody can tell what "
    "a clean-up would break. Settle this first:"
)


@dataclass(frozen=True)
class Spot:
    """One function in one file."""

    path: str
    function: Function


def find_guards(app: Path, spots: Iterable[Spot]) -> dict[Spot, list[str]]:
    """Return the visits that notice each broken function. An empty list means none.

    Args:
        app: The app's code, with the visits that were written down.
        spots: The functions to break, one at a time.

    Raises:
        BehaviorError: Nothing was written down, the app does something else by now, or
            the copy would open something real.
        CopyError: The copy didn't start.
        OSError: A file can't be read or written.
    """
    record = read_record(app)
    with _copy(app) as copy:
        if changes := check(copy):
            raise BehaviorError("\n- ".join([CHANGED, *changes]))
        return {spot: _find_guards(copy, spot, record) for spot in spots}


@contextmanager
def _copy(app: Path) -> Iterator[Path]:
    """Return a whole copy of the app without its history, and delete it afterwards."""
    with TemporaryDirectory() as folder:
        copy = Path(folder) / "app"
        leave_out = shutil.ignore_patterns(".git")
        shutil.copytree(app, copy, symlinks=True, ignore=leave_out)
        yield copy


def _find_guards(copy: Path, spot: Spot, record: Mapping[str, Any]) -> list[str]:
    """Break one function in the copy, make the visits, and mend it again."""
    path = copy / spot.path
    whole = path.read_bytes()
    broken = _break(spot, whole.decode("utf-8", errors="replace"))
    if broken is None:
        return []
    path.write_text(broken, encoding="utf-8")
    try:
        return _find_changed(copy, record)
    except CopyError:
        # It doesn't even start. Without an answer from any visit, none is named.
        return []
    finally:
        path.write_bytes(whole)


def can_break(spot: Spot, text: str) -> bool:
    """Say whether a function can be broken on purpose, so that trying means a lot."""
    return _break(spot, text) is not None


def _break(spot: Spot, text: str) -> str | None:
    """Return a file's text with one function broken, or None if that can't be done."""
    ending = PurePosixPath(spot.path).suffix.lower()
    place = spot.function.body
    if place is None or ending not in BREAKS:
        return None
    before, after = text[:place], text[place:]
    if ending != PYTHON:
        return f"{before} {BREAKS[ending]} {after}"
    line = before.rpartition("\n")[2]
    if line.strip():
        # Its code is on the line of its "def". A second copy of that would mend it.
        return None
    broken = f"{before}{BREAKS[ending]}\n{line}{after}"
    try:
        ast.parse(broken)
    except SyntaxError:
        # Its first line belongs to what's above, like a function with a decorator.
        return None
    return broken


def _find_changed(copy: Path, record: Mapping[str, Any]) -> list[str]:
    """Return each visit that comes out differently."""
    held = record["start"]
    start = Start(tuple(held["run"]), held.get("settings", {}), held.get("port"))
    changed: list[str] = []
    # The visits at the end that got no answer at all, and that nobody answered after.
    silent: list[str] = []
    with watch_copy(copy, start) as (port, is_up):
        for visit in record["visits"]:
            who, request = visit["who"], visit["request"]
            now = ask(port, request, headers_of(record, who))
            if now.status is None:
                silent.append(f"{who}: {request}")
                continue
            changed += silent
            silent.clear()
            if compare(request, visit["gets"], now):
                changed.append(f"{who}: {request}")
        if silent and not is_up(SETTLE_SECONDS):
            # The first one took the whole copy down, so the others say nothing.
            del silent[1:]
    return changed + silent
