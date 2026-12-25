"""An app with a save button that does nothing on a phone, and a report about it."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import flare
import pytest

from tests.epic.conftest import make_app
from tests.epic.fake_repo import FACTS
from tests.github.conftest import fake_github, key
from tests.github.fake import Answer, FakeGitHub, Received
from tests.lane.fake_app import OWNER, FakeApp

__all__ = ["fake_github", "key", "make_app"]

SAID = "The save button does nothing on my phone"
CODE = """\
const button = document.querySelector("#save");
// Phones send a touch, and no mouse.
button.addEventListener("mousedown", save);
"""
BROKEN = 'button.addEventListener("mousedown", save);'
DRAFT: dict[str, Any] = {
    "said": SAID,
    "kind": "bug",
    "priority": "P1",
    "hole": False,
    "title": "fix(notes): save a note on a phone",
    "goal": "A tap on Save keeps the note.",
    "code": [{"file": "page/save.js", "line": 3, "code": BROKEN}],
    "repeat": ["Open a note on a phone.", "Change a word and tap Save."],
    "expected": "The note is kept.",
    "actual": "Nothing happens, and the change is gone.",
    "done": ["A tap on Save keeps the note on a phone."],
    "lines": 5,
}

Ask = Callable[..., Any]


class PrivateApp(FakeApp):
    """The same app in a repo that strangers can't read."""

    is_private = True

    def answer(self, request: Received) -> Answer:
        """Say so when somebody asks about the repo."""
        if (request.method, request.path) == ("GET", "/repos/o/r"):
            return Answer(body=FACTS | {"private": self.is_private})
        return super().answer(request)

    def add(self, body: str, **changes: Any) -> dict[str, Any]:
        """Keep one more issue, from the person's own account."""
        return super().add(body, **({"user": OWNER} | changes))


@pytest.fixture(name="repo")
def make_repo(
    fake: FakeGitHub, app: Path, monkeypatch: pytest.MonkeyPatch
) -> PrivateApp:
    """Put the app on the pretend GitHub, with no issue in it."""
    (app / "page/save.js").write_text(CODE, encoding="utf-8")
    repo = PrivateApp(fake)
    monkeypatch.setattr(fake, "answer", repo.answer)
    return repo


@pytest.fixture(name="run")
def make_run(
    repo: PrivateApp, app: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> Ask:
    """Return a way to run the script the way the skill does."""

    def run(command: str, *options: object, exits: int = 0, **changes: Any) -> Any:
        """Return its answer, or its words when it should stop.

        A change to None takes that part out of the draft.
        """
        given = [command, "o/r", *map(str, options)]
        if command in ("file", "again"):
            draft = tmp_path / "draft.json"
            held = {
                name: each
                for name, each in (DRAFT | changes).items()
                if each is not None
            }
            draft.write_text(json.dumps(held), encoding="utf-8")
            given += ["--folder", str(app), "--draft", str(draft)]
        assert flare.main(given, api=repo.fake.url) == exits, capsys.readouterr()
        said = capsys.readouterr()
        return json.loads(said.out) if exits == 0 else said.err

    return run
