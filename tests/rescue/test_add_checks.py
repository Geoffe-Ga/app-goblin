"""The checks go next to what's there, and only GitHub's answer proves them."""

import json
import re
import subprocess  # nosec B404 - runs the workflow's own commands on a made-up app
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import rescue_repair
import yaml
from goblin.limits import CHECK_MINUTES
from goblin.rescue.repair.add_checks import (
    Checks,
    ChecksError,
    add_checks,
    find_main,
    plant,
)
from goblin.rescue.repair.behavior import BehaviorError, record
from goblin.safety.workflows import check_workflows

from tests.github.fake import Answer, FakeGitHub, running, set_pages
from tests.github.test_checks import check_run
from tests.rescue.sample import back_up, build_app, git, write_plan

THEIRS = "name: Tests\non: [push]\njobs: {}\n"
PLANTED, CLEAN = "ab" * 20, "cd" * 20
JOB = "/repos/o/r/actions/jobs/7"


@pytest.fixture(name="kiln")
def build_ready_sample(tmp_path: Path) -> Path:
    """Return a sample app on a branch, with what it does today written down."""
    folder = tmp_path / "kiln"
    folder.mkdir()
    build_app(folder)
    git(folder, "switch", "--quiet", "--create", "rescue/checks")
    record(folder, write_plan())
    return folder


@pytest.fixture(name="fake")
def fake_github(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    """Run a pretend GitHub, reached directly even where a proxy is set."""
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    with running() as fake:
        yield fake


def put(app: Path, name: str, text: str) -> None:
    """Write a file of the app's own."""
    path = app / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def read_all(app: Path) -> dict[str, bytes]:
    """Return every file of the app, without git's own and Python's caches."""
    return {
        path.relative_to(app).as_posix(): path.read_bytes()
        for path in app.rglob("*")
        if path.is_file() and not {".git", "__pycache__"} & {*path.parts}
    }


def run_workflow(app: Path, name: str) -> list[int]:
    """Run each command of a workflow the way GitHub does, up to one that fails."""
    workflow = yaml.safe_load((app / name).read_text(encoding="utf-8"))
    (job,) = workflow["jobs"].values()
    codes: list[int] = []
    for step in job["steps"]:
        if "run" in step and not any(codes):
            done = subprocess.run(  # nosec B603 B607 - commands of the made-up app
                ["bash", "-e", "-c", step["run"]],
                cwd=app,
                capture_output=True,
                check=False,
            )
            codes.append(done.returncode)
    return codes


def test_the_new_gate_runs_and_nothing_else_changed(
    kiln: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The planted check fails it, and every file that was there is as it was."""
    put(kiln, ".github/workflows/tests.yml", THEIRS)
    put(kiln, ".github/workflows/goblin-checks.yml", THEIRS)
    backup = back_up(kiln, tmp_path / "waiting")
    before = read_all(kiln)
    options = ["--app", str(kiln), "--backup", str(backup), "--app-name", "Kiln Club"]
    commands = ["--install", "echo ready", "--also", "test -f package.json"]
    capsys.readouterr()

    assert rescue_repair.main(["add-checks", *options, *commands]) == 0

    said = capsys.readouterr().out
    name = ".github/workflows/goblin-checks-2.yml"
    assert said.startswith(
        f'The checks are in {name}. GitHub calls them "Goblin checks 2".\n'
        "The reviewer's files"
    )
    after = read_all(kiln)
    assert {path: after[path] for path in before} == before
    assert run_workflow(kiln, name) == [0, 0, 0]

    assert rescue_repair.main(["plant", "--app", str(kiln)]) == 0
    assert "Planted a check that has to fail." in capsys.readouterr().out
    assert run_workflow(kiln, name) == [0, 1]
    # It fails for the planted reason, which is what prove-checks looks for.
    assert rescue_repair.main(["check", "--app", str(kiln)]) == 1
    assert capsys.readouterr().err == (
        "The app does something else than before:\n"
        "- a stranger: GET /goblin-planted-this-to-fail answered 404, and it used to "
        "answer 299.\n"
    )


def test_the_workflow_runs_on_every_change_and_holds_no_key(kiln: Path) -> None:
    """It runs code from a pull request, so it gets nothing worth taking."""
    name, title = add_checks(kiln, Checks("Kiln Club", "trunk", "3.12", ("npm ci",)))

    text = (kiln / name).read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)
    assert (workflow["name"], title) == ("Goblin checks", "Goblin checks")
    assert workflow["on"] == {"push": {"branches": ["trunk"]}, "pull_request": None}
    assert workflow["permissions"] == {"contents": "read"}
    steps = workflow["jobs"]["behavior"]["steps"]
    assert workflow["jobs"]["behavior"]["name"] == title
    assert workflow["jobs"]["behavior"]["timeout-minutes"] == CHECK_MINUTES
    assert [step["run"] for step in steps if "run" in step] == [
        "npm ci",
        "python3 tests/behavior/check_behavior.py",
    ]
    assert steps[1]["with"] == {"python-version": "3.12"}
    assert "__" not in text
    assert "\n\n      -" not in text
    report = check_workflows(kiln)
    assert (report.problems, report.unread) == ((), ())


def test_the_review_waits_for_the_new_checks(kiln: Path, tmp_path: Path) -> None:
    """A job of another workflow can have the same title already."""
    own = 'on: push\njobs:\n  one:\n    name: "Goblin checks"\n'
    put(kiln, ".github/workflows/own.yaml", own)
    backup = back_up(kiln, tmp_path / "waiting")
    options = ["--app", str(kiln), "--backup", str(backup), "--app-name", "Kiln Club"]

    assert rescue_repair.main(["add-checks", *options]) == 0

    review = (kiln / ".github/workflows/claude-review.yml").read_text(encoding="utf-8")
    waits_for = yaml.safe_load(review)["on"]["workflow_run"]["workflows"]
    assert waits_for == ["Goblin checks 2"]


def test_a_reviewer_of_their_own_stays(
    kiln: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The checks still go in."""
    name = ".github/workflows/claude-review.yml"
    put(kiln, name, THEIRS)
    backup = back_up(kiln, tmp_path / "waiting")
    options = ["--app", str(kiln), "--backup", str(backup), "--app-name", "Kiln Club"]
    capsys.readouterr()

    assert rescue_repair.main(["add-checks", *options]) == 0

    assert capsys.readouterr().out == (
        "The checks are in .github/workflows/goblin-checks.yml. GitHub calls them "
        '"Goblin checks".\n'
        "The reviewer wasn't added, and nothing of it was written: these files are "
        f"already there and differ: {name}.\n"
    )
    assert (kiln / name).read_text(encoding="utf-8") == THEIRS
    assert not (kiln / "scripts").exists()


def test_adding_them_twice_changes_nothing(kiln: Path) -> None:
    """A second thread can pick the work up."""
    first = add_checks(kiln, Checks("Kiln Club"))
    before = read_all(kiln)

    assert add_checks(kiln, Checks("Kiln Club")) == first
    assert read_all(kiln) == before


def test_nothing_is_written_on_the_main_branch(kiln: Path) -> None:
    """People may be using what's on it."""
    git(kiln, "switch", "--quiet", "main")
    with pytest.raises(ChecksError, match="You're on main"):
        add_checks(kiln, Checks("Kiln Club"))
    with pytest.raises(ChecksError, match="You're on main"):
        plant(kiln, "main")
    git(kiln, "switch", "--quiet", "--detach")
    with pytest.raises(ChecksError, match="This isn't on a branch"):
        add_checks(kiln, Checks("Kiln Club"))

    assert not (kiln / ".github").exists()


def test_the_main_branch_is_found_whatever_its_name(
    kiln: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Many apps still call it master, and some use another name."""
    git(kiln, "branch", "--move", "main", "master")
    assert find_main(kiln) == "master"
    git(kiln, "switch", "--quiet", "master")
    assert rescue_repair.main(["plant", "--app", str(kiln)]) == 1
    assert capsys.readouterr().err.startswith("You're on master.")

    git(kiln, "branch", "main")
    with pytest.raises(ChecksError, match="Say which branch people use"):
        find_main(kiln)

    git(kiln, "branch", "--move", "master", "trunk")
    copy = tmp_path / "copy"
    git(kiln, "clone", "--quiet", str(kiln), str(copy))
    assert find_main(copy) == "trunk"


def test_nothing_is_planted_in_a_file_of_the_apps_own(kiln: Path) -> None:
    """It could be anything, or lead anywhere."""
    path = kiln / "tests" / "behavior" / "behavior.json"
    whole = path.read_text(encoding="utf-8")
    for held in ("{", "{}", "[]"):
        path.write_text(held, encoding="utf-8")
        with pytest.raises(BehaviorError, match="is there already"):
            plant(kiln, "main")
    elsewhere = path.with_name("elsewhere.json")
    elsewhere.write_text(whole, encoding="utf-8")
    path.unlink()
    path.symlink_to(elsewhere)
    with pytest.raises(BehaviorError, match="is there already"):
        plant(kiln, "main")

    assert elsewhere.read_text(encoding="utf-8") == whole


def test_a_folder_that_leads_away_is_refused(kiln: Path, tmp_path: Path) -> None:
    """A link in someone else's code can lead anywhere."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (kiln / ".github").symlink_to(outside)

    with pytest.raises(ChecksError, match="leads outside the app"):
        add_checks(kiln, Checks("Kiln Club"))

    assert not list(outside.iterdir())


def test_a_link_in_the_way_is_passed_by(kiln: Path, tmp_path: Path) -> None:
    """It can lead to a file that isn't there yet, outside the app."""
    folder = kiln / ".github" / "workflows"
    folder.mkdir(parents=True)
    (folder / "goblin-checks.yml").symlink_to(tmp_path / "outside.yml")

    name, _ = add_checks(kiln, Checks("Kiln Club"))

    assert name == ".github/workflows/goblin-checks-2.yml"
    assert not (tmp_path / "outside.yml").exists()


def test_checks_with_nothing_to_check_are_refused(kiln: Path) -> None:
    """An empty gate would always pass."""
    for path in (kiln / "tests" / "behavior").iterdir():
        path.unlink()

    with pytest.raises(ChecksError, match="Write down what the app does first"):
        add_checks(kiln, Checks("Kiln Club"))
    with pytest.raises(ChecksError, match="Write down what the app does first"):
        plant(kiln, "main")


@pytest.mark.parametrize(
    "parts, problem",
    [
        ({"main_branch": 'main"]'}, "The main branch"),
        ({"python": "3"}, "Write the version"),
        ({"install": ("npm ci\nrm -rf x",)}, "Each command is one line"),
        ({"run": ("echo ${{ secrets.KEY }}",)}, "Each command is one line"),
        ({"run": ("",)}, "Each command is one line"),
    ],
)
def test_words_that_would_change_the_workflow_are_refused(
    parts: dict[str, Any], problem: str
) -> None:
    """They'd be read as a part of it."""
    with pytest.raises(ChecksError, match=problem):
        Checks("Kiln Club", **parts)


def test_a_command_with_quotes_stays_whole(kiln: Path) -> None:
    """A path with a space is common."""
    command = "cat \"My notes\" '#1' __NAME__ \\n"
    name, _ = add_checks(kiln, Checks("Kiln Club", run=(command,)))

    workflow = yaml.safe_load((kiln / name).read_text(encoding="utf-8"))
    assert workflow["jobs"]["behavior"]["steps"][-1] == {"run": command}


def test_planting_twice_plants_one(kiln: Path) -> None:
    """It's found again by its name."""
    plant(kiln, "main")
    before = read_all(kiln)

    assert plant(kiln, "main") == "The failing check is planted already."
    assert read_all(kiln) == before
    assert len(json.loads(before["tests/behavior/behavior.json"])["visits"]) == 22


def answer(fake: FakeGitHub, commit: str, *runs: dict[str, Any]) -> None:
    """Say which checks ran on a commit."""
    path = f"/repos/o/r/commits/{commit}"
    set_pages(fake, f"{path}/check-runs", [*runs], inside="check_runs")
    set_pages(fake, f"{path}/statuses", [])


def answer_log(fake: FakeGitHub, text: str) -> None:
    """Set the log of the job that failed."""
    job = {
        "name": "Goblin checks",
        "status": "completed",
        "conclusion": "failure",
        "head_sha": PLANTED,
    }
    fake.on("GET", JOB, Answer(body=job))
    fake.on("GET", f"{JOB}/logs", Answer(body=text))


def prove(fake: FakeGitHub, *more: str) -> int:
    """Ask whether the planted check was caught."""
    commits = ["--planted", PLANTED, "--clean", CLEAN]
    return rescue_repair.main(["prove-checks", "o/r", *commits, *more], fake.url)


CAUGHT = "- a stranger: GET /goblin-planted-this-to-fail answered 404, and it used to"
OLD = check_run(3, "success", name="Goblin checks")
STOPPED = check_run(7, "failure", name="Goblin checks")
PASSED = check_run(8, "success", name="Goblin checks")
RUNNING = check_run(7, None, name="Goblin checks")
ANOTHER = check_run(7, "failure", name="Goblin checks and more")
ANOTHER_APP = check_run(7, "failure", name="Goblin checks", app={"slug": "other"})


def test_a_gate_that_stops_the_planted_check_is_proved(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub ran it, and it failed for the right reason."""
    answer(fake, PLANTED, STOPPED, OLD, check_run(9, "success", name="Tests"))
    answer(fake, CLEAN, PASSED)
    answer_log(fake, CAUGHT)

    assert prove(fake) == 0
    assert capsys.readouterr().out.startswith(
        "The gate runs: GitHub stopped abababa for the check that was planted, and "
        "let cdcdcdc through."
    )


def test_the_checks_are_found_by_the_name_they_were_given(fake: FakeGitHub) -> None:
    """The app's own job can be called the same without the number."""
    theirs = check_run(9, "success", name="Goblin checks")
    ours = {"name": "Goblin checks 2"}
    answer(fake, PLANTED, STOPPED | ours, theirs)
    answer(fake, CLEAN, PASSED | ours, theirs)
    answer_log(fake, CAUGHT)

    assert prove(fake) == 1
    assert prove(fake, "--title", "Goblin checks 2") == 0


@pytest.mark.parametrize(
    "commits, log, problem",
    [
        (([], [PASSED]), CAUGHT, "The checks never ran on abababa."),
        (([STOPPED], []), CAUGHT, "The checks never ran on cdcdcdc."),
        (([ANOTHER], [PASSED]), CAUGHT, "The checks never ran on abababa."),
        (([ANOTHER_APP], [PASSED]), CAUGHT, "The checks never ran on abababa."),
        (([RUNNING], [PASSED]), CAUGHT, "The checks on abababa are still running."),
        (([PASSED], [PASSED]), CAUGHT, "The planted check failed nothing on abababa"),
        (([STOPPED], [PASSED]), "npm ci failed", "The checks on abababa failed before"),
        (([STOPPED], [STOPPED]), CAUGHT, "The checks fail on cdcdcdc too"),
    ],
    ids=[
        *("never ran", "clean never ran", "another check", "another app"),
        *("still running", "let through", "another reason", "always fails"),
    ],
)
def test_anything_less_isnt_proof(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    commits: tuple[list[dict[str, Any]], list[dict[str, Any]]],
    log: str,
    problem: str,
) -> None:
    """A gate can look finished and be open."""
    for commit, runs in zip((PLANTED, CLEAN), commits, strict=True):
        answer(fake, commit, *runs)
    answer_log(fake, log)

    assert prove(fake) == 1
    assert capsys.readouterr().err.startswith(problem)


def test_no_key_for_github_says_so(
    fake: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """It can't be asked without one."""
    monkeypatch.delenv("GH_TOKEN")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    assert prove(fake) == 1
    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"
    assert not re.search("Bearer", str(fake.received))
