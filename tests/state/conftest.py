"""Fixtures shared by the tests that look at a repo."""

import pytest

from tests.github import conftest

fake = conftest.fake_github


@pytest.fixture(name="_key", autouse=True)
def key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the script a key that opens nothing."""
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
