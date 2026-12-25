"""A skills repo with a history, an app that copied from it, and a pretend GitHub."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
import skill_drift
import sync_skills
from skill_updates import open_updates

from tests.epic.fake_repo import FakeRepo
from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub
from tests.skill_updates.fake_target import SKILLS, FakeHub, FakeTarget
from tests.test_skill_bundle import commit, git, make_app, make_source, write

ADDRESS = "https://github.com/o/skills"
Send = Callable[..., str]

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


@pytest.fixture(name="hub")
def make_hub(
    fake: FakeGitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> FakeHub:
    """Run a pretend GitHub that keeps whole repos."""
    hub = FakeHub(tmp_path)
    monkeypatch.setattr(fake, "answer", hub.answer)
    return hub


@pytest.fixture(name="one")
def make_one(hub: FakeHub, source: Path) -> FakeTarget:
    """Make repo o/one, with today's alpha and a file of its own."""
    alpha = source / SKILLS / "alpha"
    files = {
        f"{SKILLS}/alpha/{path.relative_to(alpha)}": path.read_bytes()
        for path in alpha.rglob("*")
        if path.is_file()
    }
    return hub.add("o/one", files | {"README.md": b"mine"})


@pytest.fixture(name="listing")
def make_listing(tmp_path: Path) -> Path:
    """List o/one for alpha."""
    path = tmp_path / "repos.json"
    path.write_text('[{"repo": "o/one", "skills": ["alpha"]}]', encoding="utf-8")
    return path


@pytest.fixture(name="run")
def make_run(
    app: Path,
    source: Path,
    listing: Path,
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
) -> Send:
    """Return a way to run the script, which gives back what it printed."""
    lock = {"source": ADDRESS, "commit": "ab" * 20}
    skills = {"skills": {"alpha": {}}, "left_out": ["beta"]}
    write(app / "plugin/skills.lock.json", json.dumps(lock | skills).encode())

    def run(*given: str, code: int = 0) -> str:
        """Run it against the local source and the pretend GitHub."""
        capsys.readouterr()
        arguments = [*given, "--source", str(source)]
        found = open_updates.main(arguments, app, fake.url, listing)
        printed = capsys.readouterr()
        assert found == code, printed
        return printed.err if code else printed.out

    return run
