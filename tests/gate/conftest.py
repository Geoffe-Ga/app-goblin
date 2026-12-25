"""Fixtures shared by the merge gate's tests."""

from typing import Any

import pytest
from goblin.gate import security_update
from goblin.safety.registries import NoAnswerError

from tests.github import conftest

fake = conftest.fake_github


@pytest.fixture(name="_key", autouse=True)
def key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the script a key that opens nothing."""
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)


@pytest.fixture(name="_registry", autouse=True)
def silent_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep every test away from the real registries."""

    def silent(address: str, _body: object = None) -> Any:
        raise NoAnswerError(f"{address} didn't answer.")

    monkeypatch.setattr(security_update, "fetch_json", silent)
