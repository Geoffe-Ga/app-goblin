"""Fixtures shared by the tests of decision sheets."""

import json
from pathlib import Path

import pytest

from tests.decide.salon import SHEET


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app's folder that holds the source of a sheet."""
    folder = tmp_path / "salon"
    kept = folder / "docs/goblin/decisions"
    kept.mkdir(parents=True)
    (kept / f"{SHEET['id']}.json").write_text(json.dumps(SHEET), encoding="utf-8")
    return folder
