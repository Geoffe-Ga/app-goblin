"""Say why an open issue can't be built yet.

The answer comes from GitHub alone: its labels, and the line in its text that names
what has to be merged first. The filer writes that line.
"""

import re
from collections.abc import Mapping
from typing import Any

FIRST = "Must be merged first"
WAITS_FOR = re.compile(rf"^- \*\*{FIRST}:\*\*(?P<named>.*)$", re.MULTILINE)
NUMBER = re.compile(r"(?<![\w/])#([1-9][0-9]*)\b")
# An issue that was put aside after too many failed tries carries this label.
BLOCKED = "blocked"


def why_not(issue: Any, work: Mapping[int, Any]) -> str | None:
    """Return why an issue has to wait, or None when it can be built now.

    Args:
        issue: An open issue that somebody here agreed to, as GitHub sent it.
        work: Every issue that was agreed to, open and closed, by its number. One that
            was dropped isn't in it.
    """
    if _is_blocked(issue):
        return "It's marked blocked."
    numbers = _waits_for(issue)
    if gone := [number for number in numbers if number not in work]:
        return (
            f"It waits for {_list(gone)}, which was dropped or isn't agreed work here. "
            "Ask the person what should happen with it."
        )
    if still_open := [each for each in numbers if work[each]["state"] == "open"]:
        return f"It waits for {_list(still_open)}."
    return None


def _is_blocked(issue: Any) -> bool:
    """Say whether an issue was put aside. GitHub ignores the case of a label."""
    return any(label["name"].lower() == BLOCKED for label in issue.get("labels") or ())


def _waits_for(issue: Any) -> list[int]:
    """Return the numbers of the issues that have to be merged first."""
    lines = WAITS_FOR.finditer(issue.get("body") or "")
    return [int(each) for line in lines for each in NUMBER.findall(line["named"])]


def _list(numbers: list[int]) -> str:
    """Name issues the way GitHub links them."""
    return " and ".join(f"#{number}" for number in numbers)
