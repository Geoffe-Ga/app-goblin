"""Write a report as issues that stand alone, or as a note on the one that's there."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from goblin.epic.page import CHECKS, LIMITS
from goblin.epic.preview import write_risk
from goblin.epic.ready import FIRST
from goblin.flare.check import BUG
from goblin.flare.draft import Piece, Report
from goblin.flare.place import Place
from goblin.safety.secrets import hide
from goblin.scans.finding import quiet, quoted
from goblin.spec.page import plain

ROLE = (
    "You're an engineer who knows this app. You change as little as the goal needs, "
    "and you check that what worked before still works."
)
FORMAT = (
    "One small pull request that closes this issue",
    "A failing test first, then the code that passes it",
    "A description that says what changed for the person using it, and how to undo it",
)
FIRST_LOOK = (
    "Check that this is still true before you build it. If the code has changed since, "
    "say so here and close it."
)
# What stands in front of a kind of risk, where the plan names an issue.
RISK = "Risk"
NOTHING_THERE = "Nothing in the app does this yet."


@dataclass(frozen=True)
class Around:
    """What a piece of work has to say about other issues."""

    waits_for: tuple[int, ...]
    before: tuple[int, ...]
    related: tuple[int, ...]
    # Which part of the report it is, and how many there are.
    number: int
    of: int


def write_issue(report: Report, piece: Piece, around: Around, app: Path) -> str:
    """Return what an issue says, under its hidden line.

    Args:
        report: The whole report.
        piece: The part of it that this issue builds.
        around: The other issues that it has to name.
        app: The app's folder.
    """
    parts = [
        f"## Role\n\n{ROLE}",
        f"## Goal\n\n{_words(piece.goal)}",
        f"## Context\n\n{_bullets(_list_facts(report, around))}",
        f"**In their words:**\n\n{plain(quoted(report.said))}",
        *_write_evidence(report, piece.code),
        *_write_risks(piece),
        *_write_unsure(report),
        f"## Output format\n\n{_bullets(FORMAT)}",
        f"## Done means\n\n{_boxes(piece.done)}",
        f"## Limits\n\n{_bullets(_say_limits(app))}",
    ]
    return hide("\n\n".join(parts))


def write_title(piece: Piece) -> str:
    """Return an issue's title, which others may read in a list."""
    return hide(quiet(piece.title))


def write_note(report: Report) -> str:
    """Return what a second report adds to the first."""
    parts = [
        f"**Reported again:**\n\n{plain(quoted(report.said))}",
        *_write_evidence(report, report.whole.code),
        *_write_risks(report.whole),
        *_write_unsure(report),
    ]
    return hide("\n\n".join(parts))


def _list_facts(report: Report, around: Around) -> Iterator[str]:
    """Say what kind of work this is, and which other issues belong to it."""
    yield f"**Kind:** {report.kind}"
    if around.of > 1:
        whole = _words(report.whole.goal)
        yield f"**Part {around.number} of {around.of}.** All of them together: {whole}"
    yield f"**{FIRST}:** {_numbers(around.waits_for) or 'nothing'}"
    if around.before:
        yield f"**Reported before, and closed:** {_numbers(around.before)}"
    if around.related:
        yield f"**Related:** {_numbers(around.related)}"


def _write_evidence(report: Report, code: tuple[Place, ...]) -> Iterator[str]:
    """Show the code, and how to see for yourself what's wrong."""
    shown = [
        f"`{each.file}`, line {each.line}:\n\n    {quiet(each.code)}" for each in code
    ]
    yield "### The code involved\n\n" + ("\n\n".join(shown) or NOTHING_THERE)
    if report.kind != BUG:
        return
    steps = enumerate(report.seen.repeat, 1)
    listed = "\n".join(f"{number}. {_words(step)}" for number, step in steps)
    yield (
        f"### How to repeat it\n\n{listed}\n\n"
        f"- **What should happen:** {_words(report.seen.expected)}\n"
        f"- **What happens:** {_words(report.seen.actual)}"
    )


def _write_risks(piece: Piece) -> Iterator[str]:
    """Say what could hurt the app or the people in it, in the gate's own form."""
    if piece.risks:
        lines = "\n".join(write_risk(RISK, risk) for risk in piece.risks)
        yield f"### What could go wrong\n\n{lines}"


def _write_unsure(report: Report) -> Iterator[str]:
    """Say what nobody has checked."""
    if report.seen.unsure:
        yield f"### Not certain\n\n{_bullets(map(_words, report.seen.unsure))}"


def _say_limits(app: Path) -> Iterator[str]:
    """Yield what holds for every change to the app."""
    yield FIRST_LOOK
    if (app / CHECKS).is_file():
        yield f"`./{CHECKS}` passes, and so does CI on the exact commit that merges."
    yield from LIMITS


def _words(line: str) -> str:
    """Keep a line from hiding text, calling somebody or opening a list of issues."""
    seen = plain(quiet(line))
    return f"\\{seen}" if seen.startswith("#") else seen


def _boxes(lines: Iterable[str]) -> str:
    """Return a list to tick off."""
    return "\n".join(f"- [ ] {_words(line)}" for line in lines)


def _bullets(lines: Iterable[str]) -> str:
    """Return a list for people to read."""
    return "\n".join(f"- {line}" for line in lines)


def _numbers(issues: Iterable[int]) -> str:
    """Name issues the way GitHub links them."""
    return ", ".join(f"#{number}" for number in issues)
