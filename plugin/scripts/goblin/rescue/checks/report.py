"""Write what was checked, found, fixed and not checked, and promise nothing."""

import json
import re
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from string import Template

TEMPLATE = Path(__file__).parents[4] / "templates" / "rescue_report.md"
# Words that promise what no check can show. A name like secure-json-parse is no
# promise, so what's joined to other letters by a mark is left alone.
PROMISES = re.compile(
    r"(?<![\w./@-])(?:secure[dr]?|securely|complian(?:t|ce)|bug-free"
    r"|no\s+(?:\w+\s+){0,2}vulnerabilit(?:y|ies))(?![\w/-]|\.\w)",
    re.IGNORECASE,
)
DAMAGED = "audit.json isn't as rescue_audit.py wrote it. Run that again."
NO_PROMISES = "No check can show that. Say what was looked at, and what was found."


class ReportError(ValueError):
    """The report can't be written, or it says something that it can't know."""


def find_promises(text: str) -> Iterator[str]:
    """Name each promise in a report, with its line."""
    for match in PROMISES.finditer(text):
        number = text.count("\n", 0, match.start()) + 1
        yield f'Line {number} says "{" ".join(match[0].split())}".'


def write_report(data: str, fixed: Mapping[int, int]) -> str:
    """Fill in the report.

    Args:
        data: What rescue_audit.py saved, as it is.
        fixed: The pull request that closed each leak, by its number on the list.

    Raises:
        ReportError: The data is damaged, a number isn't on the list, or the report
            would promise something.
    """
    try:
        held = json.loads(data)
        checked, fine, unsure = (held[name] for name in ("checked", "fine", "unsure"))
        leaks = [f"{leak['what']} Where: {leak['where']}." for leak in held["leaks"]]
    except (ValueError, KeyError, TypeError) as error:
        raise ReportError(DAMAGED) from error
    if unknown := sorted(fixed.keys() - set(range(1, len(leaks) + 1))):
        raise ReportError(f"There's no number {unknown[0]} on the list of leaks.")
    report = Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        checked=_bullets(checked),
        fine=_bullets(fine) or "- Nothing was noted.",
        found=_numbered(leaks) or "Nothing, in what was looked at.",
        fixed=_write_fixed(leaks, fixed),
        unsure=_bullets(unsure),
    )
    if promises := list(find_promises(report)):
        raise ReportError(f"{' '.join(promises)} {NO_PROMISES}")
    return report.rstrip() + "\n"


def _bullets(lines: Iterable[str]) -> str:
    """Write each line as one of a list."""
    return "\n".join(f"- {line}" for line in lines)


def _numbered(leaks: list[str]) -> str:
    """Write each leak with the number it has on the list for the yes."""
    return "\n".join(f"{number}. {leak}" for number, leak in enumerate(leaks, 1))


def _write_fixed(leaks: list[str], fixed: Mapping[int, int]) -> str:
    """Say which leaks were closed, and name the ones that are still open."""
    if not leaks:
        return "There was nothing to fix."
    lines = [f"Number {number}, in #{fixed[number]}." for number in sorted(fixed)]
    still = [str(n) for n in range(1, len(leaks) + 1) if n not in fixed]
    if still:
        lines.append(f"**Still open:** {', '.join(still)}.")
    return _bullets(lines)
