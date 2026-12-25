"""Build a design page from a starting point for one kind of app.

Each folder in plugin/design/starters is one kind, with three files:

    starter.json    the questions, and the "looks" data that page.py describes.
                    "fits" holds the words that suggest.py looks for
    samples.css     the styles that only this kind has
    screens.html    a template for each screen and sample, with id="screen-NAME"

frame.html is the page around them, the same for every kind. An option has an
"id", and the styles react to it as .w[data-QUESTION=OPTION]. The first option of
a question is the suggested one. Every kind asks about "color" and "theme",
where "theme" is "light" or "dark".
"""

import json
import re
from html import escape
from pathlib import Path
from typing import Any

from goblin.design.kit import Kit
from goblin.design.wear import OWN_FONTS, wear

STARTERS = Path(__file__).resolve().parents[3] / "design" / "starters"
FRAME, DATA, STYLES, SCREENS = (
    "frame.html",
    "starter.json",
    "samples.css",
    "screens.html",
)
MEASURED = ("looks", "text", "shapes", "controls")
SHOWN = ("intro", "screens", "questions", "keep")
NO_NAME = "The app needs a name."
GAP = re.compile(r"\{\{(\w+)\}\}")


class StarterError(Exception):
    """No page can be built. The message says why."""


def kinds(folder: Path = STARTERS) -> list[str]:
    """Return every kind of app that has a starting point."""
    return sorted(path.parent.name for path in folder.glob(f"*/{DATA}"))


def build_page(
    kind: str, app: str, folder: Path = STARTERS, kit: Kit | None = None
) -> str:
    """Return a whole design page, with the app's own name on it.

    With a kit, the brand's own look is the first option of its questions.

    Raises:
        StarterError: There's no such kind, the app has no name, or the starting
            point is damaged.
    """
    name = " ".join(app.split())
    if not name:
        raise StarterError(NO_NAME)
    if kind not in kinds(folder):
        known = ", ".join(kinds(folder))
        raise StarterError(f"There's no starting point for {kind!r}, only for {known}.")
    try:
        return _fill(folder, kind, name, kit)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise StarterError(
            f"The {kind} starting point is damaged: {error!r}. "
            "Remove the plugin and add it again."
        ) from error


def read_starter(kind: str, folder: Path = STARTERS) -> dict[str, Any]:
    """Return what one kind's starting point holds."""
    held: dict[str, Any] = json.loads(_read(folder / kind / DATA))
    return held


def _fill(folder: Path, kind: str, name: str, kit: Kit | None) -> str:
    """Put one kind's parts in the gaps of the frame."""
    home = folder / kind
    held, styles = read_starter(kind, folder), _read(home / STYLES)
    if kit:
        held, styles = wear(kit, held, styles)
    links = [held["fonts"], *held.get(OWN_FONTS, ())]
    parts = {
        "app": escape(name),
        "fonts": "\n".join(
            f'<link rel="stylesheet" href="{escape(link)}">' for link in links
        ),
        "styles": styles,
        "screens": _read(home / SCREENS).replace("{{app}}", escape(name)),
        "looks": _embed({part: held[part] for part in MEASURED}),
        "questions": _embed(
            {"app": name, "kind": kind} | {part: held[part] for part in SHOWN}
        ),
    }
    # In one go, so that nothing in a part is taken for a gap.
    return GAP.sub(lambda gap: parts[gap[1]], _read(folder / FRAME))


def _read(path: Path) -> str:
    """Return the text of a file."""
    return path.read_text(encoding="utf-8")


def _embed(held: Any) -> str:
    """Write data so that no word in it can end the script that holds it."""
    return json.dumps(held, ensure_ascii=False, indent=1).replace("<", "\\u003c")
