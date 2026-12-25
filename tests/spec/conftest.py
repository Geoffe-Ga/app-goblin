"""The example from the skill, and an app's folder to put it in."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

ANSWERS = """# The idea

> no more phone calls, pls \U0001f4de

## Interview answers

- **A1. Who it's for:** Customers of one salon.
- **A2. What it must do first:** Let someone book a visit.
- **A3. What it must never do:** Show a customer's number to another customer.
- **A4. What it remembers:** A name, a number and a time.
- **A5. Where it runs:** A web page. *(App Goblin's guess)*
- **A6. What done looks like:** A week with half the calls.
- **A7. Payments:** Dropped.
"""
SHEET = {
    "id": "2026-12-25-salon",
    "title": "Salon Calls",
    "decisions": [
        {
            "id": "database",
            "title": "Where bookings live",
            "options": [{"id": "postgres", "label": "Postgres"}],
        }
    ],
}
SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "write-spec"


def read_example() -> dict[str, Any]:
    """Return the spec that the skill tells Claude to follow."""
    text = (SKILL / "references" / "spec-data.md").read_text(encoding="utf-8")
    (example,) = re.findall(r"```json\n(.*?)```", text, re.DOTALL)
    held: dict[str, Any] = json.loads(example)
    return held


@pytest.fixture(name="held")
def make_data() -> dict[str, Any]:
    """Return a spec's data that a test may change."""
    return read_example()


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app's folder with its planning folder."""
    folder = tmp_path / "salon"
    (folder / "docs/goblin").mkdir(parents=True)
    return folder


def add_sheet(app: Path, sheet: dict[str, Any]) -> None:
    """Keep a decision sheet with the app."""
    folder = app / "docs/goblin/decisions"
    folder.mkdir(exist_ok=True)
    path = folder / f"{sheet['id']}.json"
    path.write_text(json.dumps(sheet), encoding="utf-8")


@pytest.fixture(name="settled")
def make_settled_app(app: Path) -> Path:
    """Make an app whose interview and decisions are done."""
    (app / "docs/goblin/IDEA.md").write_text(ANSWERS, encoding="utf-8")
    add_sheet(app, SHEET)
    return app
