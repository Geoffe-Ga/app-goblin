"""Bring a damaged state file back, and work out which yeses went missing.

Files, issues and merged work say how far an app is, and that's enough to name
its step. They can't say yes for the person. So a yes that's gone is asked for
again, and nothing here ever writes one.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from goblin.approvals.store import mend
from goblin.state.steps import Found, Step, name_the_step


def _has(name: str) -> Callable[[Found], bool]:
    """Match an app that already has this planning file."""
    return lambda found: name in found.files


# What shows that an app got past each yes. Nothing on GitHub shows that a
# half-built app got its own two, for leaks and for the refactor.
_PASSED: tuple[tuple[str, Callable[[Found], bool]], ...] = (
    ("interview", lambda found: found.interview_done or "DECISIONS.md" in found.files),
    ("decisions", _has("DECISIONS.md")),
    ("scope", _has("SCOPE.md")),
    ("setup", lambda found: found.has_repo and "SCOPE.md" in found.files),
    ("epic", lambda found: found.issues in ("open", "closed")),
    ("design", _has("DESIGN.md")),
    ("launch", _has("LAUNCH.md")),
)


@dataclass(frozen=True)
class Repaired:
    """Where the app is, the yeses still on record, and those to ask for again."""

    step: Step
    kept: tuple[str, ...]
    lost: tuple[str, ...]


def repair(app: Path, found: Found) -> Repaired | None:
    """Take the damage out of the state file, or return None if there's none.

    Args:
        app: The app's clone, or the folder where its plan waits.
        found: What a look at its files and issues turned up.

    Raises:
        ApprovalError: The app has no folder for its plan.
        OSError: The file can't be read or written.
    """
    kept = mend(app)
    if kept is None:
        return None
    lost = tuple(step for step in _passed(found) if step not in kept)
    return Repaired(name_the_step(found), tuple(sorted(kept)), lost)


def _passed(found: Found) -> Iterator[str]:
    """Name each yes that the app must have had to get this far."""
    return (step for step, matches in _PASSED if matches(found))
