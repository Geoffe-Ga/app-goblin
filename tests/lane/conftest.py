"""An app whose plan is filed: epic 1 with issues 2 and 3, and epic 4 with issue 5."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import lane
import pytest

from tests.epic.conftest import MESSAGE, agree, file, make_app
from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub
from tests.lane.fake_app import OWNER, FakeApp
from tests.safety.test_secrets import Repo

__all__ = ["fake_github", "key", "make_app"]

Ask = Callable[..., Any]


@pytest.fixture(name="filed")
def make_filed(
    fake: FakeGitHub,
    app: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> FakeApp:
    """File the plan after a yes, the way the epic step does."""
    repo = FakeApp(fake)
    monkeypatch.setattr(fake, "answer", repo.answer)
    agree(app, repo)
    assert file(app, repo) == 0
    for issue in repo.issues:
        issue["user"] = OWNER
    repo.plan = app
    capsys.readouterr()
    fake.received.clear()
    return repo


@pytest.fixture(name="run")
def make_run(
    filed: FakeApp, capsys: pytest.CaptureFixture[str], request: pytest.FixtureRequest
) -> Ask:
    """Return a way to run the script the way the skill does.

    It holds the person's yes and a clone, unless a test names others.
    """

    def run(command: str, *options: object, code: int = 0) -> Any:
        """Return its answer, or its words when it should stop."""
        given = [command, "o/r", *map(str, options)]
        if command in ("start", "merge"):
            if "--folder" not in given:
                given += ["--folder", str(request.getfixturevalue("clone").root)]
            if "--message" not in given:
                given += ["--message", MESSAGE]
        assert lane.main(given, api=filed.fake.url) == code, capsys.readouterr()
        said = capsys.readouterr()
        return json.loads(said.out) if code == 0 else said.err

    return run


@pytest.fixture(name="clone")
def make_clone(
    tmp_path: Path, filed: FakeApp, app: Path, monkeypatch: pytest.MonkeyPatch
) -> Repo:
    """Clone the app from a folder, and switch to the branch of issue 2.

    The machine is new, so git knows nobody's name there and doesn't guess one.
    """
    settings = tmp_path / "gitconfig"
    settings.write_text("[user]\n\tuseConfigOnly = true\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    there = tmp_path / "github/o/r.git"
    there.mkdir(parents=True)
    filed.origin = Repo(there)
    filed.origin.git("config", "core.bare", "true")
    here = tmp_path / "clone"
    here.mkdir()
    clone = Repo(here)
    clone.git("remote", "add", "origin", str(there))
    for name in ("docs", "scripts"):
        shutil.copytree(app / name, here / name)
    clone.commit(README_md="Hello\n")
    clone.git("push", "--quiet", "origin", "main")
    clone.git("switch", "--quiet", "--create", "lane/2")
    return clone
