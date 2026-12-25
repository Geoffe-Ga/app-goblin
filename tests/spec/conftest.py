"""The example from the skill, and an app's folder to put it in."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "write-spec"


@pytest.fixture(name="held")
def read_example() -> dict[str, Any]:
    """Return the spec that the skill tells Claude to follow. A test may change it."""
    text = (SKILL / "references" / "spec-data.md").read_text(encoding="utf-8")
    (example,) = re.findall(r"```json\n(.*?)```", text, re.DOTALL)
    held: dict[str, Any] = json.loads(example)
    return held


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app's folder with its planning folder."""
    folder = tmp_path / "salon"
    (folder / "docs/goblin").mkdir(parents=True)
    return folder
