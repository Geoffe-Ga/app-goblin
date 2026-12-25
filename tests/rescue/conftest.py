"""The sample app, built once and read by every test."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.rescue.sample import Backend, build_app, run_backend


@pytest.fixture(name="app", scope="session")
def build_sample(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return the built app. A test that changes it builds its own."""
    return build_app(tmp_path_factory.mktemp("kiln-club"))


@pytest.fixture(name="backend")
def run_sample(app: Path) -> Iterator[Backend]:
    """Return the app's backend with fresh data."""
    with run_backend(app) as backend:
        yield backend
