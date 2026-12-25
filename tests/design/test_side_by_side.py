"""Real people settle a design choice, after the launch and the owner's yes."""

import json
import re
import shlex
import shutil
import subprocess  # nosec B404 - git lists a sample app's files
import sys
from itertools import chain
from pathlib import Path
from typing import Any

import approvals
import pytest
import side_by_side
from goblin.approvals.store import COVERS
from goblin.deploy.prepare import Settings, prepare
from goblin.design.ab import STATE, Plan, TrialError, count_needed, read_trial

ROOT = Path(__file__).parents[2]
SAMPLE = ROOT / "tests/deploy/sample_app"
SKILL = ROOT / "plugin/skills/side-by-side/SKILL.md"
COMMAND = re.compile(r'python3 "\$\{CLAUDE_PLUGIN_ROOT\}/scripts/(\w+)\.py" (.*)')
SAID = "2026-12-25T10:00"
STYLE = '<style>[data-side-by-side="b"] button { order: -1 }</style>'
PLAN = {
    "--name": "big-button",
    "--page": "/",
    "--today": "a small gray button under the list",
    "--new": "a big button above the list",
    "--goal": "book a visit",
    "--counts": "POST /bookings",
    "--now": "10",
    "--hoped": "15",
    "--a-week": "300",
}


@pytest.fixture(name="app")
def launched_app(tmp_path: Path) -> Path:
    """Return a made-up salon's app that's open to people, with a second version."""
    app = Path(shutil.copytree(SAMPLE, tmp_path / "app"))
    prepare(app, Settings("Salon", "example/salon", "salon.server:app"))
    (app / "salon/launched.txt").write_text("Launched.\n", encoding="utf-8")
    (app / "docs/goblin").mkdir(parents=True)
    live = {"address": "https://sample-salon.up.railway.app"}
    (app / "docs/goblin/live.json").write_text(json.dumps(live), encoding="utf-8")
    with (app / "index.html").open("a", encoding="utf-8") as page:
        page.write(STYLE)
    subprocess.run(["git", "init", "-q", str(app)], check=True)  # nosec B603 B607
    return app


def give_the_server_a_folder(app: Path) -> Path:
    """Lay the same app out with its server one folder further down."""
    (app / "backend").mkdir()
    for name in ("salon", "tests", "requirements.txt"):
        (app / name).rename(app / "backend" / name)
    return app / "backend"


def plan(app: Path, **changes: str) -> int:
    """Write the plan, with some of its parts changed."""
    parts = PLAN | {f"--{name}": value for name, value in changes.items()}
    words = chain.from_iterable(parts.items())
    return side_by_side.main(["plan", "--folder", str(app), *words])


def say_yes(app: Path) -> None:
    """Show the page and store the person's yes to it."""
    folder = ["side-by-side", "--folder", str(app)]
    assert approvals.main(["ask", *folder]) == 0
    stored = [*folder, "--message", SAID, "--from", "chat"]
    assert approvals.main(["record", *stored]) == 0


def start(app: Path) -> int:
    """Start the test."""
    dated = ["--message", SAID, "--date", "2026-12-26"]
    return side_by_side.main(["start", "--folder", str(app), *dated])


def stop(app: Path) -> int:
    """Stop the test."""
    return side_by_side.main(["stop", "--folder", str(app), "--date", "2027-01-30"])


def files_of(app: Path) -> dict[str, bytes]:
    """Return every file of an app, without its plan and without git's own."""
    return {
        path.relative_to(app).as_posix(): path.read_bytes()
        for path in app.rglob("*")
        if path.is_file() and not {".git", "docs", "__pycache__"} & {*path.parts}
    }


def page_of(app: Path) -> str:
    """Return the page that the person reads."""
    return (app / "docs/goblin/SIDE_BY_SIDE.md").read_text(encoding="utf-8")


def test_cant_start_before_the_launch(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Even a yes from earlier doesn't put a test in front of nobody."""
    assert plan(app) == 0
    say_yes(app)
    (app / "salon/launched.txt").unlink()
    before = files_of(app)

    assert start(app) == 1
    assert plan(app) == 1

    refused = "The app isn't open to real people yet, so there's nobody to ask."
    assert capsys.readouterr().err.count(refused) == 2
    assert files_of(app) == before


def test_an_app_that_isnt_ready_for_railway_cant_have_one(app: Path) -> None:
    """Without what runs online, there's no place for the test."""
    (app / "salon/online.py").unlink()

    assert plan(app) == 1


def test_the_page_says_what_people_get_and_what_is_counted(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person reads only this before they answer."""
    assert plan(app) == 0

    assert "SIDE_BY_SIDE.md, whole, and ask for their yes." in capsys.readouterr().out
    said = page_of(app)
    for line in (
        "- **Half of them:** a small gray button under the list\n",
        "- **The other half:** a big button above the list\n",
        "- **Where:** https://sample-salon.up.railway.app/\n",
        "- **Done:** how many of them then book a visit. The app counts it when "
        "`POST /bookings` works.\n",
        "No names, no addresses, and nothing about one person.\n",
        "needs about 686 people for each version, so 1,372 in all",
        "a real rise from 10 to 15 in 100 from plain luck. With 300 people a week, "
        "that's about 5 weeks.\n",
    ):
        assert line in said


@pytest.mark.parametrize(
    ("a_week", "is_long"), [("115", False), ("114", True), ("1", True)]
)
def test_says_when_the_test_would_take_too_long(
    a_week: str, is_long: bool, app: Path
) -> None:
    """Three months for one button isn't worth it."""
    assert plan(app, **{"a-week": a_week}) == 0

    assert ("That's long. Picking by eye" in page_of(app)) == is_long


def test_a_test_can_be_planned_when_nobody_knows_how_many_come(app: Path) -> None:
    """Then the page just doesn't say how many weeks it takes."""
    words = chain.from_iterable(it for it in PLAN.items() if it[0] != "--a-week")

    assert side_by_side.main(["plan", "--folder", str(app), *words]) == 0

    assert "from 10 to 15 in 100 from plain luck.\n" in page_of(app)


def read_skill() -> str:
    """Return the whole skill."""
    return SKILL.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("now", "hoped", "needed"),
    [(0.10, 0.15, 686), (0.02, 0.04, 1141), (0.5, 0.6, 388), (0.4, 0.8, 23)],
)
def test_a_smaller_change_needs_more_people(
    now: float, hoped: float, needed: int
) -> None:
    """Half the change takes about four times as many."""
    assert count_needed(now, hoped) == needed


def test_starts_only_after_a_yes_to_this_page(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A page that was changed after the yes isn't the one they agreed to."""
    assert plan(app) == 0
    assert start(app) == 1
    assert "No side-by-side yes is recorded." in capsys.readouterr().err
    say_yes(app)
    assert plan(app, new="no button at all") == 0
    assert start(app) == 1

    assert "changed after the side-by-side yes" in capsys.readouterr().err
    assert "side_by_side" not in str(files_of(app))


def test_a_yes_to_another_page_than_the_plan_doesnt_count(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whoever edits the page by hand would have the person agree to that."""
    assert plan(app) == 0
    page = app / "docs/goblin/SIDE_BY_SIDE.md"
    page.write_text("A small test.\n", encoding="utf-8")
    say_yes(app)

    assert start(app) == 1

    assert "SIDE_BY_SIDE.md doesn't say what the plan says." in capsys.readouterr().err


def test_both_versions_have_to_look_different(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otherwise people would be counted for nothing."""
    page = app / "index.html"
    page.write_text(page.read_text("utf-8").replace(STYLE, ""), encoding="utf-8")
    assert plan(app, new='[data-side-by-side="b"]') == 0
    say_yes(app)

    assert start(app) == 1
    assert "both versions would look the same" in capsys.readouterr().err

    script = app / "src/main.ts"
    script.write_text("document.documentElement.dataset.sideBySide;", "utf-8")
    assert start(app) == 0


def test_the_app_still_passes_its_own_tests_with_the_test_in_it(app: Path) -> None:
    """They show both versions, count people and look for anything that's kept."""
    assert plan(app) == 0
    say_yes(app)
    assert start(app) == 0

    ran = subprocess.run(  # nosec B603 - this Python, on a copy of the sample app
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=app,
        env={"PYTHONPATH": str(app)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert ran.returncode == 0, ran.stdout + ran.stderr
    code = (app / "salon/side_by_side.py").read_text(encoding="utf-8")
    assert 'TEST = "big-button"\nPAGE = "/"\nGOAL = ("POST", "/bookings")\n' in code
    assert not re.search(r"__[A-Z_]+__", code)
    assert "\napp = SideBySide(web, " in (app / "salon/online.py").read_text("utf-8")


def test_stopping_leaves_the_app_as_it_was(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person can stop any day, and nothing of the test stays in the app."""
    before = files_of(app)
    assert plan(app) == 0
    say_yes(app)
    assert start(app) == 0
    assert files_of(app) != before
    capsys.readouterr()

    assert stop(app) == 0

    assert files_of(app) == before
    assert "Took the test out of salon/online.py\n" in capsys.readouterr().out
    trial = read_trial(app)
    assert (trial.started, trial.stopped) == ("2026-12-26", "2027-01-30")
    assert stop(app) == 1
    assert capsys.readouterr().err == "No test is running.\n"


def test_works_with_a_folder_for_each_side(app: Path) -> None:
    """Repo setup lays a new app out that way."""
    home = give_the_server_a_folder(app)
    before = files_of(app)
    assert plan(app) == 0
    say_yes(app)

    assert start(app) == 0
    assert (home / "salon/side_by_side.py").is_file()
    assert (home / "tests/test_side_by_side.py").is_file()
    assert stop(app) == 0

    assert files_of(app) == before


@pytest.mark.parametrize(
    "name", ["salon/side_by_side.py", "tests/test_side_by_side.py"]
)
def test_never_writes_over_someones_file(
    name: str, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Stopping would remove it, and it may be the only copy."""
    (app / name).write_text("# Mine.\n", encoding="utf-8")
    before = files_of(app)
    assert plan(app) == 0
    say_yes(app)

    assert start(app) == 1

    assert capsys.readouterr().err.startswith(f"{name} is there already.")
    assert files_of(app) == before


def test_a_newer_plugin_can_stop_an_older_test(
    app: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Updates arrive while a test runs, and the person can still stop any day."""
    before = files_of(app)
    assert plan(app) == 0
    say_yes(app)
    assert start(app) == 0
    monkeypatch.setattr("goblin.design.ab.TEMPLATES", app / "nowhere")

    assert stop(app) == 0

    assert files_of(app) == before


def test_only_one_test_runs_at_a_time(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With two, nobody could tell which one people reacted to."""
    assert plan(app) == 0
    say_yes(app)
    assert start(app) == 0

    assert start(app) == 1
    assert plan(app, name="blue-button") == 1

    assert capsys.readouterr().err.count("The test big-button is running.") == 2
    assert stop(app) == 0
    assert plan(app, name="blue-button") == 0


def test_never_removes_what_someone_changed(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Their change may be the only copy."""
    assert plan(app) == 0
    say_yes(app)
    assert start(app) == 0
    with (app / "salon/side_by_side.py").open("a", encoding="utf-8") as code:
        code.write("# Mine.\n")
    before = files_of(app)

    assert stop(app) == 1

    assert capsys.readouterr().err.startswith("salon/side_by_side.py was changed")
    assert files_of(app) == before


def test_only_ever_removes_its_own_two_files(app: Path) -> None:
    """Someone could put another name in the record."""
    assert plan(app) == 0
    say_yes(app)
    assert start(app) == 0
    record = app / "docs/goblin" / STATE
    held = record.read_text(encoding="utf-8").replace("side_by_side.py", "server.py")
    record.write_text(held, encoding="utf-8")
    before = files_of(app)

    assert stop(app) == 1

    assert files_of(app) == before


def test_says_so_when_the_app_starts_another_way(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A guess here could take the whole app offline."""
    online = app / "salon/online.py"
    text = online.read_text(encoding="utf-8").replace("\napp = ", "\nmine = ")
    online.write_text(text, encoding="utf-8")
    assert plan(app) == 0
    say_yes(app)

    assert start(app) == 1

    assert "online.py isn't the way App Goblin wrote it." in capsys.readouterr().err
    assert not (app / "salon/side_by_side.py").exists()


def test_says_so_when_the_app_ends_another_way_after_the_start(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whoever changed it knows best how to take the test out."""
    assert plan(app) == 0
    say_yes(app)
    assert start(app) == 0
    with (app / "salon/online.py").open("a", encoding="utf-8") as online:
        online.write("# Mine.\n")
    before = files_of(app)

    assert stop(app) == 1

    assert "SideBySide has to go off the app again." in capsys.readouterr().err
    assert files_of(app) == before


@pytest.mark.parametrize("held", ["{", "[]", "{}", '{"plan": {"name": "x"}}'])
def test_a_damaged_record_is_never_written_over(held: str, app: Path) -> None:
    """What was counted so far may still be in it."""
    record = app / "docs/goblin" / STATE
    record.write_text(held, encoding="utf-8")

    assert plan(app) == 1
    assert start(app) == 1

    assert record.read_text(encoding="utf-8") == held


def test_theres_nothing_to_start_without_a_plan(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says which command comes first."""
    assert start(app) == 1

    assert "Make one first, with the plan command." in capsys.readouterr().err


@pytest.mark.parametrize(
    ("part", "value", "problem"),
    [
        ("name", 'x"; import os', "Name the test with small letters"),
        ("page", "/a?b=1", "Write the page like /prices"),
        ("counts", "book", 'Write what counts like "POST /bookings"'),
        ("counts", 'POST /"', 'Write what counts like "POST /bookings"'),
        ("new", "two\nlines", "Write this on one line"),
        ("goal", "", "Write this on one line"),
        ("today", "x" * 301, "Write this on one line"),
        ("hoped", 10.0, "Of 100 people, more have to do it"),
        ("hoped", 100.0, "Of 100 people, more have to do it"),
        ("now", 0.0, "Of 100 people, more have to do it"),
        ("a_week", 0, "Leave the number of people a week out"),
    ],
)
def test_refuses_what_it_cant_use(part: str, value: object, problem: str) -> None:
    """The name and the paths end up in the app's own code."""
    good: dict[str, Any] = {
        "name": "big-button",
        "page": "/",
        "today": "small",
        "new": "x" * 300,
        "goal": "book",
        "counts": "POST /bookings",
        "now": 10.0,
        "hoped": 15.0,
        "a_week": 1,
    }
    Plan(**good)

    wrong: dict[str, Any] = good | {part: value}
    with pytest.raises(TrialError, match=re.escape(problem)):
        Plan(**wrong)


def test_every_command_of_the_skill_is_one_the_scripts_take() -> None:
    """A renamed option would stop the person halfway."""
    parsers = {
        "side_by_side": side_by_side.build_parser(),
        "approvals": approvals.build_parser(),
    }
    commands = COMMAND.findall(read_skill().replace("TODAY", "2026-12-26"))

    assert {script for script, _ in commands} == {*parsers, "next_idea"}
    for script, words in commands:
        if script == "next_idea":
            assert words.split()[0] in COVERS
        else:
            parsers[script].parse_args(shlex.split(words))
