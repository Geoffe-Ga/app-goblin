"""An app that has a planning folder and nothing in it yet."""

from pathlib import Path

import pytest
from goblin.teaching.record import RECORD_FILE


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make the app's folder."""
    (tmp_path / "docs" / "goblin").mkdir(parents=True)
    return tmp_path


@pytest.fixture(name="record")
def record_path(app: Path) -> Path:
    """Return where the app's record goes."""
    return app / "docs" / "goblin" / RECORD_FILE
