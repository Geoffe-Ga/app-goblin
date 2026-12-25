"""A skills repo with a history, an app that copied from it, and a pretend GitHub."""

from pathlib import Path

import pytest
import sync_skills

from tests.epic.fake_repo import FakeRepo
from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub
from tests.test_skill_bundle import make_app, make_source

__all__ = ["fake_github", "key", "make_app", "make_source"]


@pytest.fixture(name="bundled")
def make_bundled(app: Path) -> Path:
    """Copy both of the source's skills into the app."""
    assert sync_skills.main(["--add", "alpha", "beta"], root=app) == 0
    return app


@pytest.fixture(name="issues")
def make_issues(fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> FakeRepo:
    """Run a pretend GitHub that keeps the issues of repo o/r."""
    repo = FakeRepo(fake)
    monkeypatch.setattr(fake, "answer", repo.answer)
    return repo
