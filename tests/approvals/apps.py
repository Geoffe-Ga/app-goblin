"""What the approval tests share."""

import json
from pathlib import Path
from typing import Any

import approvals
import pytest

MESSAGE = "msg_01AbCdEf"
IN_CHAT = ("--message", MESSAGE, "--from", "chat")
HELD = ("--message", MESSAGE)
FILES = ("IDEA.md", "DECISIONS.md", "SPEC.md", "SCOPE.md", "DESIGN.md", "EPIC.md")
RISKS = """# Risky changes

Your yes covers these changes and no others.

- **Issue E2.6 (deleting data):** Deletes old bookings. At worst: a visit is lost. \
Undo: they can't be recovered after 30 days.
- **Issue #40 (payments, secrets):** Takes a deposit by card. At worst: someone pays \
twice. Undo: refund it.
"""


def planning(app: Path) -> Path:
    """Return the folder that holds the plan."""
    return app / "docs" / "goblin"


def run(app: Path, command: str, step: str, *options: str) -> int:
    """Run one command on this app."""
    return approvals.main([command, step, "--folder", str(app), *options])


def approve(app: Path, step: str, *files: str) -> None:
    """Show a step's files and record a yes to them."""
    named = [part for name in files for part in ("--file", name)]
    assert run(app, "ask", step, *named) == 0
    assert run(app, "record", step, *IN_CHAT) == 0


def saved(app: Path) -> dict[str, Any]:
    """Return what the state file holds."""
    state: dict[str, Any] = json.loads((planning(app) / "state.json").read_text())
    return state


def save(app: Path, state: object) -> None:
    """Replace the state file by hand."""
    (planning(app) / "state.json").write_text(json.dumps(state))


def refused(capsys: pytest.CaptureFixture[str]) -> str:
    """Return the reason, after checking that nothing looks like a success."""
    captured = capsys.readouterr()
    assert captured.out == ""
    return captured.err
