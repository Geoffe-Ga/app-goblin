"""Remember which ideas a person has had, and how much they want explained.

It's kept with the app's plan. There's no place in it for how anyone did.
"""

import json
from pathlib import Path
from typing import Any, NamedTuple

from goblin.state.look import PLANNING_FOLDER

RECORD_FILE = "teaching.json"
IDEAS = "ideas"


class RecordError(Exception):
    """The record can't be used, and the message says why."""


class Taught(NamedTuple):
    """One idea, and the stop where it was explained."""

    stop: str
    idea: str


def read_taught(app: Path) -> list[Taught]:
    """Return the ideas they've had, oldest first.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: It can't be read.
    """
    try:
        return [Taught(each["stop"], each["idea"]) for each in read_record(app)[IDEAS]]
    except (KeyError, TypeError) as error:
        raise damaged() from error


def add_taught(app: Path, taught: Taught) -> None:
    """Add one idea to the record.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: It can't be read or written.
    """
    ideas = [each._asdict() for each in (*read_taught(app), taught)]
    change_record(app, IDEAS, ideas)


def change_record(app: Path, name: str, value: object) -> None:
    """Set one entry, and leave the others as they are.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: It can't be read or written.
    """
    record = read_record(app) | {name: value}
    path = _record_path(app)
    draft = path.with_suffix(".new")
    draft.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    draft.replace(path)


def _record_path(app: Path) -> Path:
    """Return where the record belongs, whether or not it's there yet."""
    folder = app / PLANNING_FOLDER
    if not folder.is_dir():
        raise RecordError(f"There's no {PLANNING_FOLDER} in {app}.")
    return folder / RECORD_FILE


def read_record(app: Path) -> dict[str, Any]:
    """Return everything in the record, or an empty one.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: It can't be read.
    """
    empty: dict[str, Any] = {IDEAS: []}
    path = _record_path(app)
    try:
        record: dict[str, Any] = empty | json.loads(path.read_bytes())
    except FileNotFoundError:
        return empty
    except (ValueError, TypeError, RecursionError) as error:
        raise damaged() from error
    return record


def damaged() -> RecordError:
    """Say what to do about a record that can't be read."""
    return RecordError(
        f"{RECORD_FILE} is damaged. Put back its last good version from git, or "
        "delete it. Then some ideas may come up again, at the usual depth."
    )
