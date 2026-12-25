"""Keep the choices the goblin made by itself, where the person can see them.

They weren't worth a card on a sheet. Each has a reason and a way to change it.
When one changes, only the decisions that rest on it are asked about again.
"""

import json
import re
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from goblin.decide.page import decisions_path, put_part, write_data
from goblin.decide.sheet import ID, DecisionsError, list_titles
from goblin.state.look import PLANNING_FOLDER

# How the spec points at one: (default: `hosting`)
IN_THE_SPEC = re.compile(rf"\(default: `({ID})`\)")
# A spec written by hand can number its features, like F03. The others are kept as
# spec/booking, so they can't be taken for a decision.
NUMBERED = re.compile(r"[A-Z]{1,4}[0-9]{1,4}")
FEATURE_PREFIX = "spec/"
FEATURE = re.compile(rf"{NUMBERED.pattern}|{FEATURE_PREFIX}{ID}")
PART = "defaults"
WRONG_ID = "Use small letters, digits and hyphens for the ID."
INTRO = (
    "None of these seemed worth a question. To change one, say so in the chat. "
    "Nothing else is asked again, except what rests on it."
)


@dataclass(frozen=True)
class Default:
    """One choice the goblin made by itself.

    matters_for names the decisions and features that rest on it. ask_again
    holds the decisions that were made under another choice, with that choice.
    """

    id: str
    title: str
    choice: str
    reason: str
    change: str
    matters_for: tuple[str, ...] = ()
    ask_again: dict[str, str] = field(default_factory=dict)


def defaults_path(app: Path) -> Path:
    """Return where an app keeps the goblin's own choices."""
    return app / PLANNING_FOLDER / "defaults.json"


def load_defaults(app: Path) -> list[Default]:
    """Return every choice the goblin made by itself.

    Raises:
        DecisionsError: The file isn't as it was written.
    """
    path = defaults_path(app)
    if not path.exists():
        return []
    try:
        return [
            _read_default(each) for each in json.loads(path.read_text(encoding="utf-8"))
        ]
    except (ValueError, KeyError, TypeError) as error:
        raise DecisionsError(f"{path} can't be read: {error!r}") from error


def _read_default(held: dict[str, Any]) -> Default:
    """Return one choice, if every part of it is what it should be.

    Raises:
        TypeError: A part is missing, or isn't made of words.
    """
    parts = {**held}
    names, again = parts.pop("matters_for"), parts.pop("ask_again")
    if not (isinstance(names, list) and isinstance(again, dict)):
        raise TypeError(names, again)
    words = [*names, *again, *again.values(), *parts.values()]
    if not all(isinstance(each, str) for each in words):
        raise TypeError(words)
    return Default(**parts, matters_for=tuple(names), ask_again=again)


def check_whole(default: Default) -> None:
    """Refuse a choice that lacks a part, or whose ID can't be one."""
    empty = [
        each.name
        for each in fields(default)
        if isinstance(getattr(default, each.name), str)
        and not getattr(default, each.name).strip()
    ]
    if empty:
        raise DecisionsError(f"It has no {empty[0]}.")
    if not re.fullmatch(ID, default.id):
        raise DecisionsError(WRONG_ID)


def forget_asking(defaults: list[Default], names: set[str]) -> list[Default]:
    """Return the choices without the decisions that were made afresh."""
    return [
        replace(
            each,
            ask_again={n: was for n, was in each.ask_again.items() if n not in names},
        )
        for each in defaults
    ]


def write_files(app: Path, page: str, defaults: list[Default]) -> dict[Path, str]:
    """Return the two files that show these choices, starting from this page.

    Raises:
        DecisionsError: Someone changed that part of the page by hand.
    """
    part = write_part(defaults, list_titles(app))
    return {
        defaults_path(app): write_data([asdict(each) for each in defaults]),
        decisions_path(app): put_part(page, PART, part),
    }


def write_part(defaults: list[Default], titles: dict[str, str]) -> str:
    """Write the goblin's own choices for people to read."""
    parts = ["## What the goblin chose by itself", INTRO]
    for each in defaults:
        lines = {
            "Why": each.reason,
            "To change it": each.change,
            "Matters for": ", ".join(
                titles.get(n, n.removeprefix(FEATURE_PREFIX)) for n in each.matters_for
            ),
            "Ask again about": ", ".join(titles.get(n, n) for n in each.ask_again),
        }
        parts += [
            f"### {each.title}",
            f"**{each.choice}** (`{each.id}`)",
            "\n".join(f"- **{name}:** {text}" for name, text in lines.items() if text),
        ]
    return "\n\n".join(parts)


def find_unlisted(app: Path, defaults: list[Default]) -> list[str]:
    """Name the choices that the spec rests on and that aren't in the list."""
    spec = app / PLANNING_FOLDER / "SPEC.md"
    text = spec.read_text(encoding="utf-8") if spec.exists() else ""
    return sorted({*IN_THE_SPEC.findall(text)} - {each.id for each in defaults})
