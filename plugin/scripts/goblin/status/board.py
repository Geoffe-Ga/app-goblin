"""Say how a person's apps are doing, in words and as one page.

The words always come, because not every place can show a page. The page holds the same
words, in the same order, and no fact of its own. The colors and the drawn path repeat
what the words say, so nobody has to see them.
"""

import re
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from typing import Any

from goblin.github.checks import FAILED
from goblin.state.steps import STEPS
from goblin.status.report import tell

PLUGIN = Path(__file__).resolve().parents[3]
TEMPLATE = PLUGIN / "templates" / "dashboard" / "page.html.tmpl"
# The goblin's picture. Until there's one, the page goes without.
GOBLIN = PLUGIN / "brand" / "goblin.svg"
# Only an app that somebody began elsewhere takes this step, and it comes first.
RESCUE, *PATH = STEPS


def write_text(found: dict[str, Any], read_at: datetime) -> str:
    """Return everything that the page says, to read in the chat.

    Args:
        found: What `report` found.
        read_at: When it did.
    """
    lines = [f"- {app['line']}" for app in (*found["apps"], *found["unreadable"])]
    parts = [found["summary"], "\n".join(lines), *say_notes(read_at)]
    return "\n\n".join(filter(None, parts))


def write_page(found: dict[str, Any], read_at: datetime, goblin: Path = GOBLIN) -> str:
    """Return the page.

    Args:
        found: What `report` found.
        read_at: When it did.
        goblin: Where the picture is.

    Raises:
        OSError: The plugin's own files can't be read.
    """
    cards = [*map(_draw_app, found["apps"]), *map(_draw_unread, found["unreadable"])]
    picture = goblin.read_text(encoding="utf-8").strip() if goblin.is_file() else ""
    values = {
        "__GOBLIN__": (
            f'<div class="goblin" aria-hidden="true">{picture}</div>' if picture else ""
        ),
        "__SUMMARY__": escape(found["summary"]),
        "__APPS__": "\n".join(cards),
        "__NOTES__": "\n".join(f"<p>{escape(note)}</p>" for note in say_notes(read_at)),
    }
    # One pass, so a name that looks like a blank is never filled in itself.
    blank = re.compile("|".join(values))
    template = TEMPLATE.read_text(encoding="utf-8")
    return blank.sub(lambda place: values[place[0]], template)


def say_notes(read_at: datetime) -> tuple[str, str]:
    """Say which steps there are, and how old this is, because a page doesn't change."""
    now = read_at.astimezone(UTC)
    return (
        f"The path: {', '.join(PATH)}. An app that began elsewhere starts with "
        f"{RESCUE}.",
        f"Read from GitHub on {now:%B} {now.day}, {now.year} at {now:%H:%M} UTC.",
    )


def _draw_app(app: dict[str, Any]) -> str:
    """Draw one app, with what waits on the person standing out."""
    name, step, is_open, main, waiting = tell(app)
    path = "".join(_draw_path(app["step"]))
    parts = [
        _tag("h2", name),
        _tag("p", step, "step"),
        f'<div class="path" aria-hidden="true">{path}</div>',
        _tag("p", is_open),
        _tag("p", main, "broken" if app["main"] == FAILED else ""),
        _tag("p", waiting, "yours" if app["waits_on_you"] else ""),
    ]
    return _card(parts, "app")


def _draw_unread(app: dict[str, str]) -> str:
    """Draw an app that couldn't be read, so that it can't look quiet."""
    name, rest = app["line"].split(" ", 1)
    return _card([_tag("h2", name), _tag("p", rest, "broken")], "app unread")


def _draw_path(step: str) -> Iterator[str]:
    """Draw each step of the path as done, reached or still to come."""
    path = [RESCUE, *PATH] if step == RESCUE else PATH
    at = path.index(step)
    for place in range(len(path)):
        look = "done" if place < at else "here" if place == at else ""
        yield f'<i class="{look}"></i>' if look else "<i></i>"


def _card(parts: Iterable[str], look: str) -> str:
    """Put an app's parts together."""
    return "\n".join([f'<article class="{look}">', *parts, "</article>"])


def _tag(name: str, words: str, look: str = "") -> str:
    """Put words in an element. They can't become part of the page's code."""
    dressed = f' class="{look}"' if look else ""
    return f"<{name}{dressed}>{escape(words)}</{name}>"
