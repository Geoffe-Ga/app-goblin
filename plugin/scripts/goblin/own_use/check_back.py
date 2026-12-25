"""Ask on a day the person picked whether their app is worth more of their time.

At the launch they write down what would make it worth more, before they know how it
goes. On the day they get their own words back. Every question and every answer stays
in the app's repo with its date.
"""

import json
from datetime import date
from http import HTTPStatus
from pathlib import Path
from typing import Any

from goblin.approvals.source import Yes
from goblin.github.client import Client, GitHubError
from goblin.safety.quote import show_hidden
from goblin.state.look import PLANNING_FOLDER, bytes_on_github

FILE = "check_back.json"
KEEP, LEAVE, SHUT = "keep-going", "leave-it", "shut-it-down"
PARTS = ("on", "worth", "written", "message", "answer")

QUESTION = """\
On {written} you wrote down what would make your app worth more of your time:

{worth}

{day} Should we keep going, leave it as it is, or shut it down?"""
TODAY = "Today is the day you picked to look back."
LATE = "You picked {day} to look back, and that has passed."
NOTE = (
    "{day} was the day that the person picked to look back at the app. Do that with "
    "the go-live skill's page about looking back."
)
DAMAGED = f"{FILE} is damaged. Put back its last good version from git."
NO_WORDS = "Say what would make the app worth more, in their words."
NOTHING = "Nobody has picked a day to look back."


class LookBackError(Exception):
    """It can't be saved or read. The message says why."""


def save_day(
    app: Path, on: date, worth: str, yes: Yes, today: date
) -> tuple[Path, str | None]:
    """Keep what would make the app worth more, and the day to ask about it.

    Args:
        app: A clone of the app's repo.
        on: The day they picked.
        worth: What they wrote, in their own words.
        yes: The message they wrote it in.
        today: The day it is where they are.

    Returns:
        The file, and the day that this one replaces if nobody had answered it yet.

    Raises:
        LookBackError: The day has passed, they wrote nothing, or the file is damaged.
        OSError: The file can't be read or written.
    """
    if on <= today:
        raise LookBackError(f"{on} isn't after today. Ask for another day.")
    if not worth.strip():
        raise LookBackError(NO_WORDS)
    before = _read(app)
    asks = [each for each in before if each["answer"]]
    replaced = next((str(each["on"]) for each in before if not each["answer"]), None)
    new = {
        "on": on.isoformat(),
        "worth": worth.strip(),
        "written": today.isoformat(),
        "message": yes.message,
        "answer": None,
    }
    return _write(app, [*asks, new]), replaced


def find_question(app: Path, today: date) -> str | None:
    """Return what to ask the person, if their day has come.

    Raises:
        LookBackError: No day is open, or the file is damaged.
        OSError: The file can't be read.
    """
    asked = _find_open(_read(app))
    day = date.fromisoformat(asked["on"])
    if day > today:
        return None
    worth = "\n".join(f"> {show_hidden(line)}" for line in asked["worth"].splitlines())
    said = TODAY if day == today else LATE.format(day=day)
    return QUESTION.format(written=asked["written"], worth=worth, day=said)


def next_day(app: Path) -> date:
    """Return the day they picked.

    Raises:
        LookBackError: No day is open, or the file is damaged.
        OSError: The file can't be read.
    """
    return date.fromisoformat(_find_open(_read(app))["on"])


def save_answer(app: Path, choice: str, yes: Yes, today: date) -> Path:
    """Keep what they decided, and when.

    It can be before the day, because nobody has to wait with a decision.

    Raises:
        LookBackError: No day is open, or the file is damaged.
        OSError: The file can't be read or written.
    """
    asks = _read(app)
    answer = {"choice": choice, "on": today.isoformat(), "message": yes.message}
    _find_open(asks)["answer"] = answer
    return _write(app, asks)


def note_for(client: Client, repo: str, today: date) -> str | None:
    """Return a note when the day has come and nobody has asked them yet.

    Raises:
        GitHubError: GitHub failed.
    """
    address = f"/repos/{repo}/contents/{PLANNING_FOLDER}/{FILE}"
    try:
        asked = _find_open(_parse(bytes_on_github(client, address)))
    except GitHubError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            return None
        raise
    except LookBackError as error:
        return None if str(error) == NOTHING else str(error)
    day = date.fromisoformat(asked["on"])
    return NOTE.format(day=day) if day <= today else None


def _find_open(asks: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the question that waits for its day or for an answer."""
    for asked in asks:
        if not asked["answer"]:
            return asked
    raise LookBackError(NOTHING)


def _read(app: Path) -> list[dict[str, Any]]:
    """Return every question so far, the oldest first."""
    try:
        return _parse((app / PLANNING_FOLDER / FILE).read_bytes())
    except FileNotFoundError:
        return []


def _parse(raw: bytes) -> list[dict[str, Any]]:
    """Read the file, and refuse one that a person or a merge broke."""
    try:
        asks: list[dict[str, Any]] = json.loads(raw)["asks"]
        for asked in asks:
            date.fromisoformat(asked["on"])
            if {*asked} != {*PARTS} or not isinstance(asked["worth"], str):
                raise LookBackError(DAMAGED)
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise LookBackError(DAMAGED) from error
    return asks


def _write(app: Path, asks: list[dict[str, Any]]) -> Path:
    """Write the file in one move, so a cut-off write can't damage it."""
    path = app / PLANNING_FOLDER / FILE
    if not path.parent.is_dir():
        raise LookBackError(f"There's no {PLANNING_FOLDER} in {app}.")
    draft = path.with_name(f"{FILE}.new")
    try:
        draft.write_text(json.dumps({"asks": asks}, indent=2) + "\n", encoding="utf-8")
        draft.replace(path)
    finally:
        draft.unlink(missing_ok=True)
    return path
