"""After a clean-up, the person hears what got better, and what got worse."""

import json
from pathlib import Path

import pytest
import rescue_refactor
from goblin.epic.data import epic_path
from goblin.rescue.files import read_app
from goblin.rescue.refactor.guards import Spot
from goblin.rescue.refactor.plan import Plan, Planner, next_epic, save_epic
from goblin.rescue.refactor.ranking import rank

from tests.rescue.sample import commit, git
from tests.rescue.tangled import tangle, write
from tests.rescue.watched import ONE, PAGE, write_app

TWO_TANGLES = tangle(34, "sync") + tangle(12, "book")
SCOPE = (
    "Everything that was merged in between counts here, the clean-up and all else. The "
    "numbers don't say whether the app still does the same. The visits do.\n"
)


@pytest.fixture(name="club")
def start_app(tmp_path: Path) -> Path:
    """Return an app with tangled code and two visits, in a repo."""
    app = write_app(tmp_path / "app", [ONE, PAGE], app_py=TWO_TANGLES)
    git(app, "init", "--quiet", "--initial-branch=main")
    commit(app, "Begin")
    return app


def plan(app: Path) -> str:
    """Plan a clean-up of the worst function, merge the plan and return its commit."""
    code = read_app(app)
    worst = rank(app, code).tangles[0]
    spot = Spot(worst.path, worst.functions[0])
    before, name = next_epic(app)
    planner = Planner(name, code, {spot: ["a stranger: GET /one"]})
    planner.add(spot)
    save_epic(app, before, name, Plan(planner.issues, 0))
    commit(app, "Plan it")
    return git(app, "rev-parse", "--short=7", "HEAD").strip()


def report(app: Path, *more: str) -> int:
    """Run the command the way the skill does."""
    return rescue_refactor.main(["report", "--app", str(app), *more])


def test_a_clean_up_that_helped(club: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The numbers come first, and then what they mean."""
    start = plan(club)
    write(club, app_py=tangle(9, "sync") + tangle(12, "book"))
    commit(club, "Untangle it")
    end = git(club, "rev-parse", "--short=7", "HEAD").strip()

    assert report(club) == 0

    assert capsys.readouterr().out == (
        "E1, Untangle the code: the app when this was planned, and now "
        f"({start} to {end})\n\n"
        "- Functions that are hard to follow: 2 before, 1 now.\n"
        "- The most ways through one function: 34 before, 12 now.\n"
        "- Lines of code: 46 before, 21 now.\n"
        "- Visits that watch the app: 2 before, 2 now.\n\n"
        "This code is easier to change than before the clean-up. 2 functions were hard "
        "to follow before, and 1 is now. The most tangled one had 34 ways through it, "
        "and now the most is 12. With up to 10 ways through it, a function is easy to "
        f"follow. None of these numbers got worse.\n\n{SCOPE}"
    )


def test_it_says_when_a_number_got_worse(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Even when the whole of it got better."""
    plan(club)
    write(club, app_py=tangle(5, "sync") + tangle(14, "book"), new_py=tangle(20, "all"))
    path = club / "tests/behavior/behavior.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(held | {"visits": [ONE]}), encoding="utf-8")
    write(club, more_py="\n\n" + "a = 1\n" * 1200)
    commit(club, "Move the tangle around")

    assert report(club) == 0

    page = capsys.readouterr().out
    assert "\n- Lines of code: 46 before, 1,239 now. **That's worse.**\n" in page
    assert "- Visits that watch the app: 2 before, 1 now. **That's worse.**\n" in page
    assert "ways through one function: 34 before, 20 now.\n" in page
    assert "easier to change than before the clean-up. 2 functions were hard" in page
    assert (
        "What got worse: the code is 1193 lines longer, the app is watched by 1 visit "
        "less, book in app.py has 14 ways through it, up from 12, and all in new.py is "
        "new and has 20 ways through it.\n"
    ) in page
    assert "None of these" not in page


def test_a_clean_up_can_make_all_of_it_worse(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Then the first sentence says so."""
    plan(club)
    write(club, app_py=TWO_TANGLES + tangle(40, "last"))
    commit(club, "Add more")

    assert report(club) == 0

    page = capsys.readouterr().out
    assert "hard to follow: 2 before, 3 now. **That's worse.**\n" in page
    assert "one function: 34 before, 40 now. **That's worse.**\n" in page
    assert "\n\nThis code is harder to change than before the clean-up. 2 fun" in page


def test_a_function_that_only_moved_didnt_get_worse(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person would look for a mistake that isn't there."""
    plan(club)
    write(club, app_py=tangle(34, "sync"), book_py=tangle(12, "book"))
    commit(club, "Move it")

    assert report(club) == 0

    page = capsys.readouterr().out
    assert "This code is about as hard to change as before the clean-up. 2 " in page
    assert "None of these numbers got worse.\n" in page


def test_code_outside_functions_is_not_the_same_in_two_files(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every file has some, so it never moves."""
    write(club, old_py="if 1: pass\n" * 30)
    commit(club, "Add a script")
    plan(club)
    write(club, new_py="if 1: pass\n" * 20)
    commit(club, "Add another")

    assert report(club) == 0
    said = "the code outside its functions in new.py is new and has 21 ways through it."
    assert said in capsys.readouterr().out


def test_an_app_with_nothing_left_to_untangle(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What nobody could count is still named."""
    plan(club)
    write(club, app_py=tangle(4), old_rb="a = 1\n")
    commit(club, "Finish it")

    assert report(club) == 0
    page = capsys.readouterr().out
    assert "2 functions were hard to follow before, and 0 are now. The most" in page
    unread = "Not counted:\n- old.rb, because its language can't be counted here.\n"
    assert page.endswith(f"{SCOPE}\n{unread}")


def test_each_clean_up_starts_where_its_own_plan_came_in(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What another branch held before the merge doesn't count."""
    git(club, "switch", "--quiet", "--create", "plan")
    plan(club)
    git(club, "switch", "--quiet", "main")
    write(club, other_py=tangle(11, "other"))
    commit(club, "Go on meanwhile")
    git(club, "merge", "--quiet", "--no-ff", "--message", "Merge the plan", "plan")
    first = git(club, "rev-parse", "--short=7", "HEAD").strip()
    write(club, app_py=tangle(12, "book"))
    commit(club, "Untangle it")
    path = epic_path(club)
    held = json.loads(path.read_text(encoding="utf-8"))
    again = json.loads(json.dumps(held["epics"][0]).replace("E1", "E2"))
    held["epics"].append(again)
    path.write_text(json.dumps(held), encoding="utf-8")
    commit(club, "Plan more")
    last = git(club, "rev-parse", "--short=7", "HEAD").strip()

    assert report(club) == 0
    assert (
        f"E2, Untangle the code: the app when this was planned, and now ({last} "
        in (capsys.readouterr().out)
    )
    assert report(club, "--epic", "E1") == 0
    page = capsys.readouterr().out
    assert f"and now ({first} to {last})\n" in page
    assert "hard to follow: 3 before, 2 now.\n" in page
    assert report(club, "--epic", "E3") == 1
    assert capsys.readouterr().err == (
        "E3 isn't a clean-up in this app's plan. These are: E1, E2.\n"
    )


def test_a_plan_that_was_damaged_once_is_passed_over(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The clean-up began with the first plan that somebody could read."""
    write(club, docs__goblin__epic_json="{half a file")
    commit(club, "Save it halfway")
    epic_path(club).unlink()
    start = plan(club)

    assert report(club) == 0
    assert f"and now ({start} to {start})\n" in capsys.readouterr().out


def test_a_plan_that_isnt_merged_has_no_beginning(
    club: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A guess would compare the wrong two apps."""
    assert report(club) == 1
    said = "There's no clean-up in docs/goblin to report on.\n"
    assert capsys.readouterr().err == said

    write(club, docs__goblin__epic_json="[]")
    commit(club, "Something else")
    epic_path(club).unlink()
    plan(club)
    git(club, "reset", "--quiet", "--soft", "HEAD~1")

    assert report(club) == 1
    assert "Git can't say when E1 was planned. Get the whole history with " in (
        capsys.readouterr().err
    )
