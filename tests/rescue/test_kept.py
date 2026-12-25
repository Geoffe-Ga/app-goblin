"""A clean-up may add tests. One that changes a test waits for the person."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import rescue_refactor
from goblin.rescue.repair import replay

from tests.rescue.sample import commit, git, reword
from tests.rescue.watched import ONE, PAGE, write_app

WAITS = "This changes tests of what the app does today, so it waits for the person:\n"
RECORD = "tests/behavior/behavior.json"
UNIT = "tests/unit/test_booking.py"


@pytest.fixture(name="club")
def start_branch(tmp_path: Path) -> Path:
    """Return an app with its tests on the main branch, and a branch to clean up on."""
    app = write_app(tmp_path, [ONE, PAGE])
    (app / UNIT).parent.mkdir()
    (app / UNIT).write_text("def test_it():\n    assert True\n", encoding="utf-8")
    (app / "kept.txt").write_text("", encoding="utf-8")
    (app / ".gitignore").write_text("kept.txt\n", encoding="utf-8")
    git(app, "init", "--quiet", "--initial-branch=main")
    commit(app, "Begin")
    git(app, "switch", "--quiet", "--create", "lane/7")
    return app


def edit(app: Path, how: Callable[[dict[str, Any]], object]) -> None:
    """Change what was written down."""
    path = app / RECORD
    held = json.loads(path.read_text(encoding="utf-8"))
    how(held)
    path.write_text(json.dumps(held), encoding="utf-8")


def check(app: Path, *more: str) -> int:
    """Run the check the way the skill does."""
    return rescue_refactor.main(["check", "--app", str(app), *more])


def test_a_clean_up_that_only_cleans_up_goes_on(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A new visit and a new test are welcome."""
    reword(club, "app.py", 'CRASH = "nowhere"', 'CRASH = "nowhere"  # It says so.')
    new = {"who": "a member", "request": "GET /one", "gets": ONE["gets"]}
    edit(club, lambda held: held["accounts"].update({"a member": {"X-Name": "ana"}}))
    edit(club, lambda held: held["visits"].insert(1, new))
    commit(club, "Clean up")
    (club / "tests/unit/test_new.py").write_text("", encoding="utf-8")
    with (club / UNIT).open("a", encoding="utf-8") as unit:
        unit.write("\n\ndef test_more():\n    assert True\n")

    assert check(club) == 0

    assert capsys.readouterr().out == (
        "The app does what it did before, and every test from before is still there. "
        "The tests have 1 more than before.\n"
    )


def test_nothing_new_isnt_counted(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The usual case gets the shortest answer."""
    assert check(club) == 0
    assert capsys.readouterr().out.endswith("is still there.\n")


@pytest.mark.parametrize(
    ("how", "said"),
    [
        (
            lambda held: held["visits"].pop(0),
            "a stranger: GET /one, which was taken out or moved behind a later one",
        ),
        (
            lambda held: held["visits"].reverse(),
            "a stranger: GET /page, which was taken out or moved behind a later one",
        ),
        (
            lambda held: held.update(everyone={"X-Name": "ana"}),
            "How a copy of the app starts, or who the made-up people are, in "
            "tests/behavior/behavior.json",
        ),
        (
            lambda held: held["start"].update(settings={"MODE": "new"}),
            "How a copy of the app starts, or who the made-up people are, in "
            "tests/behavior/behavior.json",
        ),
    ],
)
def test_a_changed_visit_waits_for_the_person(
    club: Path,
    how: Callable[[dict[str, Any]], object],
    said: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Even when the app still passes, because the test may watch less now."""
    edit(club, how)
    commit(club, "Clean up")

    assert check(club) == 4

    assert capsys.readouterr().err.startswith(f"{WAITS}- {said}\n\nPut these back if")


def test_another_answer_in_a_visit_waits_for_the_person(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The app and its test were changed together, so the test passes."""
    reword(club, "app.py", '"/one": (200, 1)', '"/one": (200, 2)')
    edit(club, lambda held: held["visits"][0]["gets"].update(data=2))

    assert check(club) == 4

    error = capsys.readouterr().err
    assert error.startswith(
        f"{WAITS}- a stranger: GET /one, which has another answer now\n\n"
    )
    assert "say what would be different for the people who use it.\n" in error


def test_a_person_who_signs_in_another_way_counts_as_a_change(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Somebody else's visits would look like the old ones."""
    edit(club, lambda held: held["accounts"].update({"a member": {"X-Name": "ana"}}))
    git(club, "switch", "--quiet", "main")
    commit(club, "Add a member")
    git(club, "switch", "--quiet", "--create", "lane/8")
    edit(club, lambda held: held["accounts"].update({"a member": {"X-Name": "cleo"}}))

    assert check(club) == 4
    assert "who the made-up people are" in capsys.readouterr().err


@pytest.mark.parametrize("name", [UNIT, "tests/behavior/check_behavior.py"])
def test_any_other_test_that_loses_a_line_waits_too(
    club: Path, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The issues before a clean-up may have added it to protect a page."""
    (club / name).write_text("", encoding="utf-8")
    git(club, "switch", "--quiet", "main")
    (club / name).write_text("one\ntwo\n", encoding="utf-8")
    commit(club, "Watch more")
    git(club, "switch", "--quiet", "--create", "lane/8")
    (club / name).write_text("one\nthree\n", encoding="utf-8")

    assert check(club) == 4
    said = f"{WAITS}- {name}, which lost lines that were there before\n"
    assert capsys.readouterr().err.startswith(said)

    (club / name).unlink()
    if name == UNIT:
        assert check(club) == 4
        assert f"- {name}, which was taken out\n" in capsys.readouterr().err


def test_a_newer_script_for_the_visits_is_no_change_of_a_test(club: Path) -> None:
    """The next visit that's written down brings it along."""
    script = club / "tests/behavior/check_behavior.py"
    git(club, "switch", "--quiet", "main")
    script.write_text("print('old')\n", encoding="utf-8")
    commit(club, "Use an older App Goblin")
    git(club, "switch", "--quiet", "--create", "lane/8")
    script.write_bytes(Path(replay.__file__).read_bytes())

    assert check(club) == 0


def test_code_that_isnt_a_test_may_lose_lines(club: Path) -> None:
    """That's what a clean-up is for."""
    text = (club / "app.py").read_text(encoding="utf-8")
    (club / "app.py").write_text(text.replace("    # noqa", ""), encoding="utf-8")
    (club / ".gitignore").write_text("*.txt\n", encoding="utf-8")

    assert check(club) == 0


def test_an_app_that_does_something_else_has_to_be_fixed(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person isn't asked about a mistake."""
    reword(club, "app.py", '"/one": (200, 1)', '"/one": (200, 2)')

    assert check(club) == 1

    assert capsys.readouterr().err == (
        "The app does something else than before, so this isn't only a clean-up:\n"
        "- a stranger: GET /one has something else in it now, at the top.\n"
    )


def test_only_what_happened_on_this_branch_counts(club: Path) -> None:
    """Somebody may have added a visit to the main branch since."""
    git(club, "switch", "--quiet", "main")
    edit(club, lambda held: held["visits"].append(ONE))
    commit(club, "Watch more")
    git(club, "switch", "--quiet", "lane/7")

    assert check(club) == 0


def test_goes_by_the_main_branch_on_github(club: Path, tmp_path: Path) -> None:
    """The copy here can be behind, and then old visits would look new."""
    copy = tmp_path / "copy"
    git(club, "switch", "--quiet", "main")
    git(club, "clone", "--quiet", str(club), str(copy))
    git(copy, "switch", "--quiet", "--create", "lane/8")
    git(copy, "branch", "--quiet", "--force", "main", "HEAD")
    edit(copy, lambda held: held["visits"].pop())
    commit(copy, "Watch less")
    git(copy, "branch", "--quiet", "--force", "main", "HEAD")

    assert check(copy) == 4


def test_without_visits_on_the_main_branch_nothing_begins(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """There'd be nothing to compare with."""
    git(club, "switch", "--quiet", "--orphan", "empty")
    (club / "a.py").write_text("", encoding="utf-8")
    commit(club, "Begin again")

    assert check(club, "--main-branch", "empty") == 1

    assert capsys.readouterr().err == (
        "Nothing in tests/behavior watches the app on empty. Write down what it does "
        "there first, before any clean-up.\n"
    )
    assert check(club, "--main-branch", "nowhere") == 1
    assert "git couldn't read this repo" in capsys.readouterr().err


def test_a_record_that_was_deleted_waits_for_the_person(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every visit in it is gone."""
    (club / RECORD).unlink()
    (club / "tests/behavior/check_behavior.py").unlink()

    assert check(club) == 4
    said = capsys.readouterr().err
    assert "- a stranger: GET /one, which was taken out or moved behind" in said
    assert "- tests/behavior/check_behavior.py, which was taken out\n" in said


def test_an_empty_test_that_was_deleted_waits_too(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It lost no line, and somebody put it there."""
    git(club, "switch", "--quiet", "main")
    (club / "tests/unit/__init__.py").write_text("", encoding="utf-8")
    commit(club, "Add an empty one")
    git(club, "switch", "--quiet", "--create", "lane/9")
    (club / "tests/unit/__init__.py").unlink()

    assert check(club) == 4
    said = f"{WAITS}- tests/unit/__init__.py, which was taken out\n"
    assert capsys.readouterr().err.startswith(said)
