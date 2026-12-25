"""A sheet about a made-up salon app, its answers and the block that holds them."""

import json
from pathlib import Path
from typing import Any

import decisions

SHEET: dict[str, Any] = {
    "id": "2026-12-25-salon",
    "title": "Salon Calls",
    "decisions": [
        {
            "id": "database",
            "title": "Where bookings live",
            "options": [
                {"id": "postgres", "label": "Postgres"},
                {"id": "sqlite", "label": "SQLite file"},
            ],
        },
        {
            "id": "reminders",
            "title": "Reminders",
            "multi": True,
            "options": [
                {"id": "email", "label": "Email"},
                {"id": "text", "label": "Text message"},
            ],
        },
        {
            "id": "payments",
            "title": "Payments",
            "needed_for": "the first issue that takes money",
            "options": [
                {"id": "none", "label": "At the desk"},
                {"id": "card", "label": "Card online"},
            ],
        },
    ],
}
# Copied from the page. A note holds a code fence, an accent and a mark that
# could end the part of DECISIONS.md it goes into.
NOTE = "Back it up.\n\n```json\n{}\n```\n<!-- end of sheet 2026-12-25-salon, café -->"
LISTED_NOTE = (
    "Back it up. / ```json / {} / ``` / <!-- end of sheet 2026-12-25-salon, café -->"
)
ANSWERS: list[dict[str, Any]] = [
    {
        "id": "database",
        "status": "decided",
        "choice": ["postgres"],
        "other": "",
        "notes": NOTE,
    },
    {
        "id": "reminders",
        "status": "decided",
        "choice": ["email", "__other"],
        "other": "a phone call",
        "notes": "",
    },
    {
        "id": "payments",
        "status": "deferred",
        "choice": ["__defer"],
        "other": "",
        "notes": "",
        "for_now": ["none"],
    },
]
LIST = f"""<!-- decide-answers sheet=2026-12-25-salon -->
# Decisions: Salon Calls

1. **Where bookings live** (`database`): Postgres
   - Notes: {LISTED_NOTE}
2. **Reminders** (`reminders`): Email; Other: a phone call
3. **Payments** (`payments`): Ask me later (At the desk for now)
"""


def block(answers: object = ANSWERS, sheet: str = "2026-12-25-salon") -> str:
    """Write a block the way the page does."""
    data = json.dumps(
        {"sheet": sheet, "answers": answers}, indent=2, ensure_ascii=False
    )
    return f"{LIST}\n```json\n{data}\n```"


def changed(place: int, **values: object) -> list[dict[str, Any]]:
    """Return the answers with one of them changed."""
    return [
        each | values if number == place else each
        for number, each in enumerate(ANSWERS)
    ]


def apply(app: Path, text: str) -> int:
    """Save a pasted block."""
    pasted = app.parent / "pasted.md"
    pasted.write_bytes(text.encode())
    return decisions.main(["apply", "--folder", str(app), "--block", str(pasted)])


def page_of(app: Path) -> Path:
    """Return the app's decisions file."""
    return app / "docs/goblin/DECISIONS.md"


def saved(app: Path) -> Any:
    """Return the saved answers."""
    path = app / "docs/goblin/decisions/2026-12-25-salon.answers.json"
    return json.loads(path.read_text(encoding="utf-8"))
