"""Fixtures shared by the GitHub helper's tests."""

from collections.abc import Iterator

import pytest

from tests.github.fake import FakeGitHub, running


@pytest.fixture(name="fake")
def fake_github(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    """Run a pretend GitHub, reached directly even where a proxy is set."""
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv("NO_PROXY", "*")
    with running() as fake:
        yield fake


@pytest.fixture(name="_key", autouse=True)
def key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the script a key that opens nothing."""
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
