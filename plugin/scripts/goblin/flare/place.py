"""Find a line of the app's code, and name a bug by it."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.scans.finding import Finding, find_line


@dataclass(frozen=True)
class Place:
    """One line of the app's code, where it is now."""

    file: str
    line: int
    code: str

    @property
    def as_finding(self) -> Finding:
        """Look at it the way a scan does, so both give it the same name."""
        return Finding("", self.file, self.line, self.code, "", "", "", hole=False)


def find_place(app: Path, held: dict[str, Any]) -> Place | None:
    """Return where some code in a draft is now, or None when it isn't in the app."""
    line = held.get("line")
    given = Place(held["file"], line if isinstance(line, int) else 1, held["code"])
    found = find_line(app, given.as_finding)
    return Place(given.file, found, given.code.strip()) if found else None
