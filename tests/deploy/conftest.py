"""A made-up salon's app, the way repo setup and the first issue leave one."""

import shutil
from pathlib import Path

import pytest

SAMPLE = Path(__file__).parent / "sample_app"


@pytest.fixture(name="app")
def copy_sample_app(tmp_path: Path) -> Path:
    """Return a copy of the sample app that a test can change."""
    return Path(shutil.copytree(SAMPLE, tmp_path / "app"))
