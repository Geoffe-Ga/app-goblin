"""Count how often each tool is called, and keep nothing about who called it.

A line in the file is a tool, a version, a day and a number. There's no room in it for
an address, a time, an app or a word that anybody sent.

    python -m app_goblin.counts    print every line

Nothing is counted until APP_GOBLIN_COUNTS names a file.
"""

import logging
import os
import sqlite3
import sys
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

COUNTS_FILE = "APP_GOBLIN_COUNTS"
KEEP = timedelta(days=365)
MAKE = """
CREATE TABLE IF NOT EXISTS calls (
    tool TEXT NOT NULL,
    version TEXT NOT NULL,
    day TEXT NOT NULL,
    number INTEGER NOT NULL,
    PRIMARY KEY (tool, version, day)
) WITHOUT ROWID
"""
ADD = """
INSERT INTO calls VALUES (?, ?, ?, 1)
ON CONFLICT (tool, version, day) DO UPDATE SET number = number + 1
"""
FORGET = "DELETE FROM calls WHERE day < ?"
READ = "SELECT day, tool, version, number FROM calls ORDER BY day, tool, version"
NOT_SAVED = "A call wasn't counted, because the file for it can't be written."
NO_FILE = f"Nothing is counted here. Set {COUNTS_FILE} to a file first."
WAIT_SECONDS = 1.0

logger = logging.getLogger(__name__)


def today() -> date:
    """Return the day in UTC, which is the same for every caller."""
    return datetime.now(UTC).date()


class Counts:
    """The calls of each day, in one small file."""

    def __init__(
        self,
        file: Path,
        tools: frozenset[str],
        version: str,
        day: Callable[[], date] = today,
    ) -> None:
        """Say where the file is, and which tools there are.

        Args:
            file: Where to keep the counts. It's made at the first call.
            tools: The only names that are ever saved. A caller can send any name.
            version: The version of App Goblin that answers.
            day: Tells which day it is.
        """
        self._file = file
        self._tools = tools
        self._version = version
        self._day = day
        self._is_failing = False

    def add(self, tool: object) -> None:
        """Count one call. If that fails, the caller still gets an answer.

        It's counted before the tool runs, so it counts even if the tool then fails.
        The log says once that the file can't be written, and again only after it
        worked in between.
        """
        if not isinstance(tool, str) or tool not in self._tools:
            return
        now = self._day()
        try:
            with closing(self._open()) as held, held:
                held.execute(MAKE)
                held.execute(ADD, (tool, self._version, now.isoformat()))
                held.execute(FORGET, ((now - KEEP).isoformat(),))
        except sqlite3.Error:
            if not self._is_failing:
                logger.exception(NOT_SAVED)
            self._is_failing = True
        else:
            self._is_failing = False

    def _open(self) -> sqlite3.Connection:
        """Open the file. The caller waits a second at most when it's busy."""
        return sqlite3.connect(self._file, timeout=WAIT_SECONDS)


def find_file() -> Path | None:
    """Return the file that the owner named, or None when counting is off."""
    name = os.environ.get(COUNTS_FILE)
    return Path(name) if name else None


def read_counts(file: Path) -> list[tuple[str, str, str, int]]:
    """Return each day, tool, version and number, the oldest day first."""
    if not file.exists():
        return []
    with closing(sqlite3.connect(file)) as held:
        return list(held.execute(READ))


def main() -> int:
    """Print the counts for the owner."""
    file = find_file()
    if file is None:
        print(NO_FILE, file=sys.stderr)
        return 1
    for line in read_counts(file):
        print(*line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
