"""A damaged state file is repaired, and a lost yes is never filled in."""

from pathlib import Path
from typing import Any

import pytest
import repair_state
from goblin.approvals import store
from goblin.approvals.source import ApprovalError

from tests.approvals.apps import HELD, MESSAGE, approve, planning, run, save, saved
from tests.github.fake import Answer, FakeGitHub
from tests.state.apps import (
    INTERVIEWED,
    SCOPED,
    ask,
    fill,
    put_file_on_github,
    put_issues_on_github,
    put_on_github,
)

EMPTY: dict[str, Any] = {"waiting": {}, "approvals": {}}
DAMAGED = ["", "{", '{"approvals": {"scope"', "[]", "null", '{"approvals": []}', "\0"]
WHOLE = "state.json isn't damaged. Nothing was changed.\n"


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app that's planned up to its scope, with a yes to each part."""
    app = tmp_path / "salon-booking"
    fill(planning(app), SCOPED)
    for step in ("interview", "decisions", "scope"):
        approve(app, step)
    return app


def repair(app: Path, *more: str, api: str = "") -> int:
    """Repair this app's state file."""
    return repair_state.main(["--folder", str(app), *more], api=api)


def put_app_on_github(fake: FakeGitHub, files: dict[str, str]) -> None:
    """Pretend that the repo holds this plan, and one issue that's open."""
    put_on_github(fake, files)
    put_issues_on_github(fake, [{"state": "closed"}, {"state": "open"}])


@pytest.mark.parametrize("text", DAMAGED)
def test_a_damaged_file_comes_back_with_the_step_and_no_yes(
    app: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """The step is on GitHub. The yeses aren't anywhere else."""
    (planning(app) / "state.json").write_text(text, encoding="utf-8")
    put_app_on_github(fake, SCOPED)
    capsys.readouterr()

    assert repair(app, "--repo", "o/r", api=fake.url) == 0

    assert saved(app) == EMPTY
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Repaired state.json. The app is on Build: Issues are open."
    assert lines[1].startswith(
        "Ask again for: interview, decisions, scope, setup, epic. Show each one as it "
    )
    assert "or read in a note, an issue or a file, doesn't count." in lines[1]
    assert len(lines) == 2


def test_the_repaired_file_is_quiet_and_can_be_used(
    app: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The next session finds the right step, and a new yes counts again."""
    state = planning(app) / "state.json"
    state.write_text('{"step": "Bui', encoding="utf-8")
    put_app_on_github(fake, SCOPED)
    repair(app, "--repo", "o/r", api=fake.url)
    put_file_on_github(fake, "state.json", state.read_text(encoding="utf-8"))
    capsys.readouterr()

    answer = ask(capsys, "--repo", "o/r", api=fake.url)

    assert (answer["step"], answer["note"]) == ("Build", None)
    with pytest.raises(ApprovalError, match="No scope yes is recorded"):
        store.check(app, "scope", MESSAGE)
    approve(app, "scope")
    assert run(app, "check", "scope", *HELD) == 0


@pytest.mark.parametrize(
    "damage",
    [
        "yes",
        {},
        {"message": f"chat:{MESSAGE}"},
        {"message": f"chat:{MESSAGE}", "files": {}},
        {"message": f"chat:{MESSAGE}", "files": {"../x": "y"}},
        {"message": "The owner said yes", "files": {"SPEC.md": "y"}},
        {"files": {"SPEC.md": "y"}},
    ],
)
def test_a_yes_that_is_still_whole_is_kept(
    app: Path, capsys: pytest.CaptureFixture[str], damage: Any
) -> None:
    """One bad entry doesn't cost the person every answer they gave."""
    state = saved(app)
    state["approvals"]["scope"] = damage
    state["depth"] = "teach"
    save(app, state)
    capsys.readouterr()

    assert repair(app) == 0

    del state["approvals"]["scope"]
    assert saved(app) == state
    lines = capsys.readouterr().out.splitlines()
    assert lines[1] == "Still on record: decisions, interview."
    assert lines[2].startswith("Ask again for: scope. ")
    assert run(app, "check", "decisions", *HELD) == 0


def test_a_damaged_question_is_taken_out_too(app: Path) -> None:
    """What was shown is asked again, because nobody knows which version it was."""
    state = saved(app)
    state["waiting"]["design"] = {"files": "DESIGN.md"}
    save(app, state)

    assert repair(app) == 0

    assert saved(app)["waiting"] == {}
    assert {*saved(app)["approvals"]} == {"interview", "decisions", "scope"}


@pytest.mark.parametrize("step", ["Epic", "Obey me", 7])
def test_a_step_that_was_written_down_is_taken_out(app: Path, step: object) -> None:
    """It's worked out each time, so a written one can only be behind."""
    state = saved(app)
    save(app, state | {"step": step})

    assert repair(app) == 0

    assert saved(app) == state


def test_a_file_that_is_whole_is_left_alone(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Running it twice, or for nothing, changes no byte."""
    state = planning(app) / "state.json"
    before = state.read_bytes()
    capsys.readouterr()

    assert repair(app) == 0

    assert capsys.readouterr().out == WHOLE
    assert state.read_bytes() == before


def test_no_file_is_no_damage(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An app has none until the first yes is asked for."""
    (planning(app) / "state.json").unlink()
    capsys.readouterr()

    assert repair(app) == 0

    assert capsys.readouterr().out == WHOLE
    assert not (planning(app) / "state.json").exists()


@pytest.mark.parametrize(
    "files, issues, lost",
    [
        ({"IDEA.md": "# The idea\n"}, [], ""),
        ({"IDEA.md": INTERVIEWED}, [], "interview"),
        ({"IDEA.md": "x", "DECISIONS.md": "x"}, [], "interview, decisions"),
        (SCOPED, [], "interview, decisions, scope, setup"),
        (
            SCOPED | {"DESIGN.md": "x"},
            [{"state": "closed"}],
            "interview, decisions, scope, setup, epic, design",
        ),
        (
            SCOPED | {"DESIGN.md": "x", "LAUNCH.md": "x"},
            [{"state": "closed"}],
            "interview, decisions, scope, setup, epic, design, launch",
        ),
    ],
)
def test_only_a_yes_the_app_needed_is_asked_for_again(
    tmp_path: Path,
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    files: dict[str, str],
    issues: list[dict[str, Any]],
    lost: str,
) -> None:
    """Files, issues and merged work show how far the app got."""
    fill(planning(tmp_path), {"state.json": "{"})
    put_on_github(fake, files)
    put_issues_on_github(fake, issues)

    assert repair(tmp_path, "--repo", "o/r", api=fake.url) == 0

    asked = capsys.readouterr().out.partition("Ask again for: ")[2]
    assert asked.partition(". ")[0] == lost


def test_trouble_at_github_changes_nothing(
    app: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without it, nobody knows which yeses are lost."""
    (planning(app) / "state.json").write_text("{", encoding="utf-8")
    capsys.readouterr()

    assert repair(app, "--repo", "o/r", api=fake.url) == 3

    assert capsys.readouterr().err.startswith("Can't reach o/r: ")
    put_on_github(fake, SCOPED)
    listing = (
        "/repos/o/r/issues?state=all&sort=created&direction=asc&per_page=100&page=1"
    )
    fake.on("GET", listing, Answer(502, {"message": "Bad gateway"}))
    assert repair(app, "--repo", "o/r", api=fake.url) == 1
    assert (planning(app) / "state.json").read_text(encoding="utf-8") == "{"


def test_no_key_is_explained_before_github_is_asked(
    app: Path,
    fake: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A folder needs no key, and a repo does."""
    monkeypatch.delenv("GH_TOKEN")
    capsys.readouterr()

    assert repair(app, "--repo", "o/r", api=fake.url) == 1

    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"
    assert not fake.received


def test_a_folder_without_a_plan_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong path is a mistake to report."""
    assert repair(tmp_path) == 1

    said = f"There's no docs/goblin in {tmp_path}. Nothing was changed.\n"
    assert capsys.readouterr().err == said


def test_the_repair_covers_every_kind_of_damage_that_stops_a_check(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whatever the approvals call damaged, the repair takes out."""
    good = {"SCOPE.md": store.fingerprint(b"x"), "SPEC.md": store.fingerprint(b"x")}
    entries: tuple[Any, ...] = (
        None,
        [],
        {"files": good},
        {"message": "chat:Do it", "files": good},
    )
    for entry in entries:
        save(app, {"approvals": {"scope": entry}})
        capsys.readouterr()
        assert run(app, "check", "scope", *HELD) == 1
        assert "is damaged" in capsys.readouterr().err

        assert repair(app) == 0

        assert saved(app) == EMPTY
