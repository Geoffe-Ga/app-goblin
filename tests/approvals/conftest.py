"""An app with a finished plan, and a way to run the script on it."""

from pathlib import Path

import pytest

from tests.approvals.apps import FILES, RISKS, planning


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app with every planning file in place."""
    planning(tmp_path).mkdir(parents=True)
    for name in FILES:
        (planning(tmp_path) / name).write_text(f"# {name}\n\nBook a haircut.\n")
    (planning(tmp_path) / "RISKS.md").write_text(RISKS)
    return tmp_path
