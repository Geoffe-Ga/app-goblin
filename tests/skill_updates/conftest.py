"""A skills repo with a history, an app that copied from it, and a pretend GitHub."""

import shutil
from pathlib import Path

import pytest
import skill_drift
import sync_skills

from tests.epic.fake_repo import FakeRepo
from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub
from tests.test_skill_bundle import commit, git, make_app, make_source

__all__ = ["fake_github", "key", "make_app", "make_source"]


@pytest.fixture(name="bundled")
def make_bundled(app: Path) -> Path:
    """Copy both of the source's skills into the app."""
    assert sync_skills.main(["--add", "alpha", "beta"], root=app) == 0
    return app


@pytest.fixture(name="sgsg", autouse=True)
def make_sgsg(tmp_path: Path, source: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Make an sgsg that puts the newest alpha into new apps."""
    repo = tmp_path / "sgsg"
    skills = repo / "reference" / "skills"
    shutil.copytree(source / ".claude" / "skills" / "alpha", skills / "alpha")
    git(tmp_path, "init", "--quiet", str(repo))
    commit(repo)
    monkeypatch.setattr(skill_drift, "SGSG_ADDRESS", str(repo))
    return repo


@pytest.fixture(name="issues")
def make_issues(fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> FakeRepo:
    """Run a pretend GitHub that keeps the issues of repo o/r."""
    repo = FakeRepo(fake)
    monkeypatch.setattr(fake, "answer", repo.answer)
    return repo
