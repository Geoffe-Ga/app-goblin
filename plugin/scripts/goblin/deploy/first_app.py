"""Make a page for an app that just went live, for the person to share.

It holds the link, what was built and what they decided. All of it is public once
it's shared, so anything that looks private is refused.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path

from goblin.deploy.launch import DONE, LAUNCHED
from goblin.deploy.record import read_live
from goblin.deploy.shared import find_in_package
from goblin.safety.quote import show_hidden
from goblin.safety.secrets import find_secrets
from goblin.state.handoff import PRIVATE
from goblin.state.look import PLANNING_FOLDER

TEMPLATE = Path(__file__).resolve().parents[3] / "templates/first-app/page.html.tmpl"
LAUNCH_DAY = re.compile(r"since (\d{4}-\d{2}-\d{2})\.")
LINK = re.compile(r"https?://|\bwww\.", re.IGNORECASE)
LONGEST_LINE = 200
NOT_LAUNCHED = (
    "The app hasn't launched yet, or it was taken back, so there's nothing to share."
)
NO_ADDRESS = 'Nothing says where the app is. Check it with "deploy.py live" first.'
EMPTY = "Say what the app does, and what the person decided."


class PageError(Exception):
    """The page can't be made. The message says why."""


@dataclass(frozen=True)
class Story:
    """What the page says, in the person's own terms."""

    name: str
    built: tuple[str, ...]
    decided: tuple[str, ...]


def make_page(app: Path, story: Story) -> str:
    """Return the page.

    Raises:
        PageError: The app hasn't launched, or a line shouldn't be public.
        RecordError: What's known about the live app is damaged.
        OSError: A file can't be read.
    """
    if not (story.built and story.decided):
        raise PageError(EMPTY)
    if problems := [*_find_private(story)]:
        raise PageError("\n".join(problems))
    if not (address := read_live(app).get("address")):
        raise PageError(NO_ADDRESS)
    values = {
        "__NAME__": escape(story.name),
        "__SINCE__": f"Open since {_read_launch_day(app)}.",
        "__ADDRESS__": escape(str(address)),
        "__BUILT__": _write_list(story.built),
        "__DECIDED__": _write_list(story.decided),
    }
    # One pass, so a line that looks like a blank is never filled in itself.
    blank = re.compile("|".join(values))
    template = TEMPLATE.read_text(encoding="utf-8")
    return blank.sub(lambda found: values[found[0]], template)


def _read_launch_day(app: Path) -> str:
    """Return the day of the launch, the way people say it."""
    done = app / PLANNING_FOLDER / DONE
    found = LAUNCH_DAY.search(done.read_text("utf-8")) if done.is_file() else None
    # Taking a launch back removes this file, and the note about it stays.
    if not (found and any(find_in_package(app, LAUNCHED))):
        raise PageError(NOT_LAUNCHED)
    day = date.fromisoformat(found[1])
    return f"{day:%B} {day.day}, {day.year}"


def _find_private(story: Story) -> Iterator[str]:
    """Name each line that has something in it that strangers shouldn't get."""
    for place, line in _each_line(story):
        kinds = [kind for kind, pattern in PRIVATE if pattern.search(line)]
        kinds += [found.kind for found in find_secrets(line)]
        if LINK.search(line):
            kinds.append("another link")
        if show_hidden(line) != line:
            kinds.append("a character that can't be seen")
        for kind in kinds:
            # The line itself isn't repeated, because it could be a key.
            yield f"Line {place} has {kind} in it. Leave that out."
        if len(line) > LONGEST_LINE or not line.strip():
            yield f"Line {place} should be one short sentence."


def _each_line(story: Story) -> Iterator[tuple[str, str]]:
    """Return each line with its place, which names it without repeating it."""
    yield "with the name", story.name
    for part, lines in (("built", story.built), ("decided", story.decided)):
        for number, line in enumerate(lines, start=1):
            yield f"{number} of what was {part}", line


def _write_list(lines: tuple[str, ...]) -> str:
    """Write each line as an entry of a list."""
    return "\n".join(f"        <li>{escape(line)}</li>" for line in lines)
