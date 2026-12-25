"""A one-line bug report becomes a merged fix after one yes, on the pretend GitHub."""

import json
from pathlib import Path
from typing import Any

import flare
import pytest

from tests.flare.conftest import CODE, DRAFT
from tests.lane.conftest import Ask, make_clone, make_filed, make_run
from tests.lane.fake_app import FakeApp
from tests.safety.git_repo import Repo

__all__ = ["make_clone", "make_filed", "make_run"]

ANSWER = "msg_02GhIjKl"
TEXT = """\
**What changed for you:** A tap on Save keeps your note on a phone.

**Why:** The button only listened to a mouse.

**How to undo it:** Revert this pull request.

Closes #{}
"""


@pytest.fixture(name="flares")
def make_flares(filed: FakeApp, capsys: pytest.CaptureFixture[str]) -> Ask:
    """Return a way to run the script behind the flare skill."""

    def flares(*options: object) -> Any:
        """Return its answer."""
        assert flare.main([*map(str, options)], api=filed.fake.url) == 0
        return json.loads(capsys.readouterr().out)

    return flares


@pytest.fixture(name="broken")
def make_broken(clone: Repo) -> Repo:
    """Merge the button that listens to a mouse only."""
    clone.git("switch", "--quiet", "main")
    write_code(clone, CODE)
    clone.git("push", "--quiet", "origin", "main")
    return clone


def write_code(clone: Repo, code: str) -> None:
    """Commit the page's code."""
    path = clone.root / "page/save.js"
    path.parent.mkdir(exist_ok=True)
    path.write_text(code, encoding="utf-8")
    clone.commit()


def test_a_bug_report_becomes_a_merged_fix_after_one_yes(
    filed: FakeApp, run: Ask, flares: Ask, broken: Repo, tmp_path: Path
) -> None:
    """The backlog has other work, and "now" comes before it."""
    draft, text = tmp_path / "draft.json", tmp_path / "text.md"
    draft.write_text(json.dumps(DRAFT), encoding="utf-8")
    folder = ("--folder", broken.root)
    made = flares("file", "o/r", *folder, "--draft", draft)
    issue = made["filed"][0]["number"]
    filed.issues[issue - 1]["user"] = filed.issues[0]["user"]
    questions = [made["ask"]["say"]]
    assert "It's marked blocked" in run("start", issue, *folder, code=4)

    said = ("--version", made["ask"]["version"], "--message", ANSWER, "--from", "chat")
    build = flares("answer", "o/r", issue, "now", *said)["build"]
    assert run("start", build, "--message", ANSWER)["branch"] == f"lane/{issue}"
    write_code(broken, CODE.replace("mousedown", "pointerdown"))
    pushed = run("push", *folder)["commit"]
    text.write_text(TEXT.format(issue), encoding="utf-8")
    opened = run("open", issue, "--title", "Save on a phone", "--body-file", text)
    (pull,) = filed.pulls
    pull.commit, pull.file = pushed, "page/save.js"
    pull.pass_checks()
    assert run("step", "--message", ANSWER)["step"] == "merge"
    merged = run("merge", opened["number"], "--message", ANSWER)

    assert (merged["merged"], merged["reviewed"]) == (True, pushed)
    assert filed.issues[issue - 1]["state"] == "closed"
    assert questions == ["Build it now, or add it to the backlog?"]
