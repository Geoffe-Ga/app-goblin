"""The salon app from the skills' own examples, with its repo set up."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import approvals
import file_epic
import pytest
from goblin.scope.choices import Choice, Scope
from goblin.scope.pages import save_plan
from goblin.spec.data import read_spec

from tests.epic.fake_repo import FakeRepo
from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub

MESSAGE = "msg_01AbCdEf"
SKILLS = Path(__file__).parents[2] / "plugin/skills"
IN_THE_REPO = ("server/main.py", "page/index.html", "scripts/check-all.sh")

__all__ = ["fake_github", "key"]

Change = Callable[[dict[str, Any]], object]


def example(page: str) -> Any:
    """Return the data that a skill shows as its example."""
    text = (SKILLS / page).read_text(encoding="utf-8")
    found = re.search(r"```json\n(.*?)```", text, re.DOTALL)
    assert found
    return json.loads(found[1])


def planning(app: Path, name: str) -> Path:
    """Return the place of one planning file."""
    return app / "docs/goblin" / name


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make a repo whose scope is set to the goblin's picks."""
    app = tmp_path / "salon"
    for name in IN_THE_REPO:
        (app / name).parent.mkdir(parents=True, exist_ok=True)
        (app / name).write_text("made by the setup\n", encoding="utf-8")
    (app / ".git").mkdir()
    planning(app, "").mkdir(parents=True)
    held = json.dumps(example("write-spec/references/spec-data.md"))
    planning(app, "spec.json").write_text(held, encoding="utf-8")
    set_scope(app)
    held = json.dumps(example("file-epic/references/epic-data.md"))
    planning(app, "epic.json").write_text(held, encoding="utf-8")
    return app


def has_today(app: Path, size: str) -> None:
    """Turn the salon's app into one that signs its staff in already."""
    path = planning(app, "spec.json")
    held = json.loads(path.read_text(encoding="utf-8"))
    seen_in = ["server/main.py"]
    held["features"][0]["today"] = {"size": "Skeletal", "seen_in": seen_in}
    held["features"][1]["today"] = {"size": size, "seen_in": seen_in}
    path.write_text(json.dumps(held), encoding="utf-8")
    planning(app, "SPEC.md").unlink()
    planning(app, "SCOPE.md").unlink()
    set_scope(app)


def set_scope(app: Path, **sizes: str) -> None:
    """Choose a size for each feature. One that isn't named gets the pick."""
    spec = read_spec(app)
    choices = tuple(
        Choice(each, sizes.get(each.id, each.pick)) for each in spec.features
    )
    save_plan(app, Scope(spec, spec.version, choices))


def change(app: Path, how: Change) -> None:
    """Change the epic's data."""
    path = planning(app, "epic.json")
    held = json.loads(path.read_text(encoding="utf-8"))
    how(held)
    path.write_text(json.dumps(held), encoding="utf-8")


def issue(held: dict[str, Any], name: str) -> dict[str, Any]:
    """Find one issue in the data."""
    every = (each for epic in held["epics"] for each in epic["issues"])
    found: dict[str, Any] = next(each for each in every if each["id"] == name)
    return found


def write(app: Path) -> int:
    """Run the script the way the skill does."""
    return file_epic.main(["write", "--folder", str(app)])


@pytest.fixture(name="repo")
def make_repo(fake: FakeGitHub, app: Path, monkeypatch: pytest.MonkeyPatch) -> FakeRepo:
    """Make a repo that holds the plan, after the person said yes to it."""
    repo = FakeRepo(fake)
    monkeypatch.setattr(fake, "answer", repo.answer)
    agree(app, repo)
    return repo


def agree(app: Path, repo: FakeRepo) -> None:
    """Show the list as it is now, take a yes to it and merge it."""
    folder = ["--folder", str(app)]
    said = ["--message", MESSAGE, "--from", "chat"]
    assert write(app) == 0
    assert file_epic.main(["show", *folder]) == 0
    assert approvals.main(["record", "epic", *folder, *said]) == 0
    repo.hold(app)


def file(app: Path, repo: FakeRepo, message: str = MESSAGE) -> int:
    """Run the script the way the skill does."""
    repo.fake.received.clear()
    command = ["file", "o/r", "--folder", str(app), "--message", message]
    return file_epic.main(command, api=repo.fake.url)
