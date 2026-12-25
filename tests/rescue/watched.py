"""Writes the small app with its visits written down, so a test can break it."""

import json
import sys
from collections.abc import Sequence
from pathlib import Path

SMALL_APP = Path(__file__).with_name("small_app.py")
ONE = {"who": "a stranger", "request": "GET /one", "gets": {"status": 200, "data": 1}}
PAGE = {
    "who": "a stranger",
    "request": "GET /page",
    "gets": {"status": 200, "other": True},
}
NOTHING = {"who": "a stranger", "request": "GET /nowhere", "gets": "nothing"}


def write_app(
    folder: Path, visits: Sequence[object], run: Sequence[str] = (), **files: str
) -> Path:
    """Write an app that has its visits written down. In a name, _ is a dot."""
    folder.mkdir(exist_ok=True)
    text = SMALL_APP.read_text(encoding="utf-8")
    for name, held in ({"app_py": text} | files).items():
        (folder / name.replace("_", ".")).write_text(held, encoding="utf-8")
    home = folder / "tests" / "behavior"
    home.mkdir(parents=True)
    start = {"run": run or [sys.executable, "app.py", "{port}"]}
    record = {"start": start, "accounts": {}, "visits": visits}
    (home / "behavior.json").write_text(json.dumps(record), encoding="utf-8")
    (home / "check_behavior.py").write_text("", encoding="utf-8")
    return folder
