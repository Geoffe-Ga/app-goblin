"""Say what a paid step costs, who charges it and how to stop it.

    show STEP   the note for one step, ready to show the person
    check       look for a price with no source, or one that's too old

The words come from references/costs.md. Exit codes: 0 done, 1 a price can't be
trusted, and why, 2 wrong command.
"""

import argparse
import re
import sys
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

COSTS = Path(__file__).resolve().parent.parent / "references" / "costs.md"
OLDEST_DAYS = 90
LOOSE_PRICE = "There's a price above the first note, with no source."
NEEDED = ("What it costs", "Who charges it", "How to stop it")
READ = "Read"

HEADING = re.compile(r"(?P<name>.+) \(`(?P<step>[a-z]+(?:-[a-z]+)*)`\)")
LINE = re.compile(r"^- \*\*(?P<label>[^*]+):\*\* (?P<words>.+)$", re.MULTILINE)
SOURCE = re.compile(r"(?P<day>\d{4}-\d{2}-\d{2}) at (?P<address>https://\S+)")


class CostError(Exception):
    """A price can't be trusted. The message says why."""


@dataclass(frozen=True)
class Source:
    """A page that was read, and the day that happened."""

    day: date
    address: str


@dataclass(frozen=True)
class Note:
    """What the person should know before one paid step."""

    step: str
    name: str
    parts: dict[str, str]
    sources: tuple[Source, ...]

    def text(self) -> str:
        """Write the note for the person."""
        parts = [f"{label}: {words}" for label, words in self.parts.items()]
        pages = [f"- {each.address} ({each.day})" for each in self.sources]
        return "\n".join([self.name, "", *parts, "", "Read at:", *pages])


def read_notes(page: str) -> dict[str, Note]:
    """Return the note for each paid step.

    Raises:
        CostError: A price has no note around it, or a note lacks a part.
    """
    opening, *sections = re.split(r"^## ", page, flags=re.MULTILINE)
    if "$" in opening.replace("${", ""):
        raise CostError(LOOSE_PRICE)
    notes = [_read_note(section) for section in sections]
    return {note.step: note for note in notes}


def _read_note(section: str) -> Note:
    """Read one section of the page."""
    title, _, body = section.partition("\n")
    heading = HEADING.fullmatch(title)
    if not heading:
        raise CostError(f'"{title}" needs a short name, like (`railway`).')
    lines = LINE.findall(body)
    parts = {label: words for label, words in lines if label != READ}
    if missing := [label for label in NEEDED if label not in parts]:
        raise CostError(f'"{title}" doesn\'t say: {", ".join(missing)}.')
    sources = tuple(
        _read_source(title, words) for label, words in lines if label == READ
    )
    if not sources:
        raise CostError(f'"{title}" has no source.')
    return Note(heading["step"], heading["name"], parts, sources)


def _read_source(title: str, words: str) -> Source:
    """Read the day and the address of one page."""
    found = SOURCE.fullmatch(words)
    if found:
        with suppress(ValueError):
            return Source(date.fromisoformat(found["day"]), found["address"])
    raise CostError(f'"{title}" needs each source as a day and an https address.')


def find_old(note: Note, today: date) -> Iterator[str]:
    """Name each page that has to be read again before its price is used."""
    for source in note.sources:
        age = (today - source.day).days
        if not 0 <= age <= OLDEST_DAYS:
            yield (
                f"{note.name}: {source.address} was read on {source.day}, and "
                f"prices last {OLDEST_DAYS} days here. Read it again, and say what "
                "it says now."
            )


def build_parser(steps: list[str]) -> argparse.ArgumentParser:
    """Describe both commands."""
    parser = argparse.ArgumentParser(
        description="Say what a paid step costs, who charges it and how to stop it."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show", help="the note for one paid step")
    show.add_argument("step", choices=steps)
    commands.add_parser("check", help="find prices that are old or have no source")
    return parser


def main(
    argv: list[str] | None = None, costs: Path = COSTS, today: date | None = None
) -> int:
    """Run one command, or say which price can't be trusted."""
    today = today or datetime.now(UTC).date()
    try:
        notes = read_notes(costs.read_text(encoding="utf-8"))
    except (CostError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    options = build_parser(sorted(notes)).parse_args(argv)
    chosen = [notes[options.step]] if options.command == "show" else [*notes.values()]
    if old := [problem for note in chosen for problem in find_old(note, today)]:
        print(*old, sep="\n", file=sys.stderr)
        return 1
    if options.command == "show":
        print(chosen[0].text())
    else:
        print(f"Every price has a source that was read in the last {OLDEST_DAYS} days.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
