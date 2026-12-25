"""Write what a thread leaves behind for the next one, in a note without secrets.

An app is built one thread at a time, so it has one note. The newest replaces the
one before, and git keeps the old ones.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.safety.quote import show_hidden
from goblin.safety.secrets import find_secrets
from goblin.state.look import PLANNING_FOLDER

HANDOFF_FILE = "HANDOFF.md"
TITLE = "# Handoff note"
LISTS = ("done", "open", "tried")
NEXT = "next"
MOST_LINES = 10
LONGEST_LINE = 300
NOTHING = "Nothing."

# A repo can be public, and a note needs no way to reach a real person. The
# examples are addresses that belong to nobody, and git's own.
EMAIL = re.compile(
    r"\b(?!git@)[\w.+-]+@(?![\w.-]*\bexample\.(?:com|net|org)\b)[\w-]+(?:\.[\w-]+)+"
)
PHONE = re.compile(
    r"(?<![\w+])(?:\+\d(?:[ ().-]{0,2}\d){7,14}"
    r"|\(\d{3}\) ?\d{3}[ .-]\d{4}"
    r"|\d{3}([ .-])\d{3}\1\d{4})(?!\w)"
)
PRIVATE = (("an email address", EMAIL), ("a phone number", PHONE))

FIELDS = 'A note has "done", "open" and "tried" as lists, "next" as text, and no more.'


class HandoffError(Exception):
    """The note can't be kept as it is. Nothing was changed."""


@dataclass(frozen=True)
class Note:
    """What one thread tells the next, each point on a line of its own."""

    done: tuple[str, ...]
    open: tuple[str, ...]
    tried: tuple[str, ...]
    next: str


def read_note(given: Any) -> Note:
    """Check the note that Claude drafted.

    Raises:
        HandoffError: A part is missing or too long, or holds what has to stay out.
    """
    if not isinstance(given, dict) or given.keys() != {*LISTS, NEXT}:
        raise HandoffError(FIELDS)
    done, still_open, tried = (_read_list(name, given[name]) for name in LISTS)
    return Note(done, still_open, tried, _read_line("The next act", given[NEXT]))


def write_page(note: Note) -> str:
    """Return the note as a page that a person can read too."""
    parts = [TITLE]
    for name in LISTS:
        lines = [f"- {line}" for line in getattr(note, name)] or [NOTHING]
        parts.append(f"## {name.capitalize()}\n\n" + "\n".join(lines))
    parts.append(f"## {NEXT.capitalize()}\n\n{note.next}")
    return "\n\n".join(parts) + "\n"


def save_note(app: Path, note: Note) -> Path:
    """Put the note beside the app's plan, in place of the last one.

    Raises:
        HandoffError: It would end up in the wrong place.
        OSError: It can't be written.
    """
    path = _place(app)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replacing it in one move means a cut-off write can't damage the last note.
    draft = path.with_name(f"{HANDOFF_FILE}.new")
    draft.unlink(missing_ok=True)
    with draft.open("xb") as file:
        file.write(write_page(note).encode())
    draft.replace(path)
    return path


def _place(app: Path) -> Path:
    """Find where the note belongs, whether or not there's one yet."""
    if not app.is_dir():
        raise HandoffError(f"{app} isn't a folder.")
    folder = app / PLANNING_FOLDER
    # A plan can lie loose in its folder. A new docs/goblin would hide it.
    if not folder.is_dir() and any(
        (app / name).is_file() for name in ("IDEA.md", "DECISIONS.md")
    ):
        raise HandoffError(
            f"The plan lies loose in {app}. Move its files to {PLANNING_FOLDER} "
            "in there first."
        )
    path = folder / HANDOFF_FILE
    if path.resolve() != app.resolve() / PLANNING_FOLDER / HANDOFF_FILE:
        raise HandoffError(f"{path} is behind a link.")
    return path


def _read_list(name: str, given: Any) -> tuple[str, ...]:
    """Read one part of the note."""
    if not isinstance(given, list):
        raise HandoffError(FIELDS)
    if len(given) > MOST_LINES:
        raise HandoffError(
            f'"{name}" has {len(given)} lines. Keep the {MOST_LINES} that the next '
            "thread needs most."
        )
    return tuple(
        _read_line(f'Line {number} of "{name}"', line)
        for number, line in enumerate(given, start=1)
    )


def _read_line(where: str, given: Any) -> str:
    """Return the words as one line, so they can't start a part of their own."""
    if not isinstance(given, str):
        raise HandoffError(FIELDS)
    line = " ".join(given.split())
    if not line:
        raise HandoffError(f"{where} is empty.")
    if len(line) > LONGEST_LINE:
        raise HandoffError(
            f"{where} has {len(line)} characters. Keep it under {LONGEST_LINE}."
        )
    # The value itself stays out of the message, because that gets printed.
    if kind := next(_what_stays_out(line), None):
        raise HandoffError(
            f"{where} holds {kind}. Leave it out, because others can read the note."
        )
    return line


def _what_stays_out(line: str) -> Iterator[str]:
    """Name each kind of thing in a line that a note never holds."""
    yield from (found.kind for found in find_secrets(line))
    yield from (kind for kind, shape in PRIVATE if shape.search(line))
    if show_hidden(line) != line:
        yield "a character that can't be seen"
