"""Read what a scan answered, and keep only what the code itself shows.

A finding is words from an AI that read the whole repo. So it can be wrong, and a
file in the repo can have told it what to say. It counts only when the line it
names is really there, and its words never leave a quote.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from goblin.safety.quote import show_hidden

TEXTS = ("title", "file", "code", "problem", "fix")
LONGEST_TITLE = 100
LONGEST_TEXT = 4000
# A shorter line, like "else:", is in nearly every file and shows nothing.
SHORTEST_CODE = 6

# The worst comes first.
SEVERITIES = ("critical", "high", "medium", "low")

NO_ANSWER = "The scan left no answer that can be read, so nothing was filed."


class BadAnswerError(Exception):
    """There's no answer to go by, which isn't the same as finding nothing."""


@dataclass(frozen=True)
class Finding:
    """One flaw that a scan says is there."""

    title: str
    file: str
    line: int
    code: str
    problem: str
    fix: str
    severity: str
    # Someone could use it to get in, to see other people's data or to run up a bill.
    hole: bool

    @property
    def fingerprint(self) -> str:
        """Name the flaw by its line of code, which words and moves don't change."""
        place = f"{self.file}\n{_squeeze(self.code)}"
        return hashlib.sha256(place.encode()).hexdigest()[:16]


def read_answer(path: Path) -> list[Finding]:
    """Return the findings in the log that Claude's action saves.

    Raises:
        BadAnswerError: The log is missing, or holds no complete answer.
    """
    try:
        said = json.loads(path.read_bytes())
        *_, last = (each for each in said if each["type"] == "result")
        findings = [*map(_read_finding, last["structured_output"]["findings"])]
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        raise BadAnswerError(NO_ANSWER) from error
    if not all(getattr(each, name).strip() for each in findings for name in TEXTS):
        raise BadAnswerError(NO_ANSWER)
    if not all(each.severity in SEVERITIES for each in findings):
        raise BadAnswerError(NO_ANSWER)
    return findings


def _read_finding(found: Any) -> Finding:
    """Read one finding, with each part as the kind it has to be."""
    texts = {name: str(found[name]) for name in TEXTS}
    # Anything but a clear no counts as a hole, so a doubt never goes public.
    hole = found["hole"] is not False
    severity = str(found["severity"])
    return Finding(line=int(found["line"]), severity=severity, hole=hole, **texts)


def find_line(repo: Path, finding: Finding) -> int | None:
    """Return the line that holds a finding's code, or None when none does.

    An AI often miscounts lines, so its number only picks between equal ones.
    """
    wanted = _squeeze(finding.code)
    if len(wanted) < SHORTEST_CODE or not _is_inside(repo, finding.file):
        return None
    try:
        text = (repo / finding.file).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    lines = enumerate(text.split("\n"), start=1)
    places = [number for number, line in lines if _squeeze(line) == wanted]
    if not places:
        return None
    return min(places, key=lambda number: abs(number - finding.line))


def _is_inside(repo: Path, name: str) -> bool:
    """Say whether a name is a file of the repo, and no link to another place."""
    path = PurePosixPath(name)
    if name != str(path) or path.is_absolute() or ".git" in path.parts:
        return False
    # Both of these fail on a name that no file can have.
    try:
        return (repo / path).resolve(strict=True) == repo.resolve() / path
    except (OSError, ValueError):
        return False


def _squeeze(code: str) -> str:
    """Drop the spaces that a formatter could change."""
    return " ".join(code.split())


def quoted(text: str) -> str:
    """Write a scan's words as a quote, so no line can pose as the goblin's own."""
    if len(text) > LONGEST_TEXT:
        text = text[:LONGEST_TEXT] + " (The rest was too long.)"
    return "\n".join(f"> {quiet(line)}" for line in text.splitlines())


def quiet(line: str) -> str:
    """Show what's hidden in a line, and let it call nobody's name."""
    return show_hidden(line).replace("@", "@\u200b")


def short_title(title: str) -> str:
    """Keep a title on one line that fits in a list."""
    line = quiet(" ".join(title.split()))
    return line if len(line) <= LONGEST_TITLE else f"{line[:LONGEST_TITLE]}..."
