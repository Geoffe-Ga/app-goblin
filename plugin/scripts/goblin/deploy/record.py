"""Remember where an app is live, in its planning folder."""

import json
from pathlib import Path
from typing import Any

from goblin.state.look import PLANNING_FOLDER

LIVE_FILE = "live.json"


class RecordError(Exception):
    """The record can't be used. The message says why."""


def read_live(app: Path) -> dict[str, Any]:
    """Return what's known about the live app. It's empty before the first deploy.

    Raises:
        RecordError: The record is damaged.
        OSError: It can't be read.
    """
    path = app / PLANNING_FOLDER / LIVE_FILE
    try:
        held = json.loads(path.read_bytes())
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError) as error:
        raise _damaged() from error
    if not isinstance(held, dict):
        raise _damaged()
    return held


def change_live(app: Path, **facts: Any) -> None:
    """Add facts to the record, or replace them, and keep the rest.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: It can't be read or written.
    """
    folder = app / PLANNING_FOLDER
    if not folder.is_dir():
        raise RecordError(f"There's no {PLANNING_FOLDER} in {app}.")
    held = json.dumps(read_live(app) | facts, indent=2, sort_keys=True) + "\n"
    # In one move, so a cut-off write can't damage it.
    draft = folder / f"{LIVE_FILE}.new"
    draft.write_text(held, encoding="utf-8")
    draft.replace(folder / LIVE_FILE)


def _damaged() -> RecordError:
    """Explain why nothing in the record can be used."""
    return RecordError(
        f"{LIVE_FILE} is damaged. Put back its last good version from git."
    )
