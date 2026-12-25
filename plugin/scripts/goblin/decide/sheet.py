"""Read the source of a decision sheet: its questions and their options."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.state.look import PLANNING_FOLDER

# The page adds these two choices to every question.
LATER, OTHER = "__defer", "__other"
# The builder allows no other ID, so one can't lead out of the folder.
ID = r"[a-z0-9][a-z0-9-]{0,47}"


class DecisionsError(Exception):
    """Nothing was saved, and this says why."""


@dataclass(frozen=True)
class Decision:
    """One question on a sheet. Its options go from ID to label."""

    id: str
    title: str
    options: dict[str, str]
    multi: bool


@dataclass(frozen=True)
class Sheet:
    """A decision sheet, as far as reading its answers needs it."""

    id: str
    title: str
    decisions: tuple[Decision, ...]


def sheet_path(app: Path, sheet_id: str) -> Path:
    """Return where an app keeps the source of a sheet."""
    return app / PLANNING_FOLDER / "decisions" / f"{sheet_id}.json"


def answers_path(app: Path, sheet_id: str) -> Path:
    """Return where an app keeps the answers to a sheet."""
    return sheet_path(app, sheet_id).with_suffix(".answers.json")


def read_sheet(app: Path, sheet_id: str) -> Sheet:
    """Return a sheet that was saved with the app.

    Raises:
        DecisionsError: There's no such file, or it isn't that sheet.
    """
    path = sheet_path(app, sheet_id)
    try:
        sheet = _understand(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError as error:
        raise DecisionsError(
            f"There's no {path}. Save the sheet's source there first."
        ) from error
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise DecisionsError(f"{path} can't be read as a sheet: {error!r}") from error
    if sheet.id != sheet_id:
        raise DecisionsError(f"{path} holds another sheet, {sheet.id}.")
    return sheet


def _understand(source: dict[str, Any]) -> Sheet:
    """Pick what's needed from a source that the page's builder has checked."""
    return Sheet(
        id=source["id"],
        title=source["title"],
        decisions=tuple(
            Decision(
                id=each["id"],
                title=each["title"],
                options={option["id"]: option["label"] for option in each["options"]},
                multi=bool(each.get("multi")),
            )
            for each in source["decisions"]
        ),
    )
