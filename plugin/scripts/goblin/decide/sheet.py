"""Read the source of a decision sheet: its questions and their options."""

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from goblin.state.look import PLANNING_FOLDER

# The page adds these two choices to every question.
LATER, OTHER = "__defer", "__other"
# The builder allows no other ID, so one can't lead out of the folder.
ID = r"[a-z0-9][a-z0-9-]{0,47}"


class DecisionsError(Exception):
    """This can't go on, and the message says why. Nothing was saved."""


@dataclass(frozen=True)
class Decision:
    """One question on a sheet. Its options go from ID to label.

    needed_for names the first work that can't start until it's settled.
    """

    id: str
    title: str
    options: dict[str, str]
    multi: bool
    needed_for: str = "any work that depends on it"


@dataclass(frozen=True)
class Sheet:
    """A decision sheet, as far as reading its answers needs it."""

    id: str
    title: str
    decisions: tuple[Decision, ...]


def path_in_app(sheet_id: str) -> PurePosixPath:
    """Return where a sheet's source is, seen from the app's folder."""
    return PurePosixPath(PLANNING_FOLDER, "decisions", f"{sheet_id}.json")


def sheet_path(app: Path, sheet_id: str) -> Path:
    """Return where an app keeps the source of a sheet."""
    return app / path_in_app(sheet_id)


def answers_path(app: Path, sheet_id: str) -> Path:
    """Return where an app keeps the answers to a sheet."""
    return sheet_path(app, sheet_id).with_suffix(".answers.json")


def list_sheets(app: Path) -> list[Sheet]:
    """Return every sheet that was saved with the app, answered or not."""
    paths = (app / PLANNING_FOLDER / "decisions").glob("*.json")
    names = sorted(path.stem for path in paths)
    return [read_sheet(app, name) for name in names if not name.endswith(".answers")]


def list_titles(app: Path) -> dict[str, str]:
    """Return what each decision is about, under its name with its sheet."""
    return {
        f"{sheet.id}/{decision.id}": decision.title
        for sheet in list_sheets(app)
        for decision in sheet.decisions
    }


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
                needed_for=each.get("needed_for") or Decision.needed_for,
            )
            for each in source["decisions"]
        ),
    )
