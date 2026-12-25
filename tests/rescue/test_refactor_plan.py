"""The ranking becomes small issues, and each names the visits that protect it."""

import json
from pathlib import Path
from typing import Any

import approvals
import file_epic
import pytest
import rescue_refactor
import rescue_repair
from goblin.approvals.risks import read_list
from goblin.epic.data import read_epics
from goblin.rescue.refactor.plan import MOST, list_targets

from tests.epic.conftest import change, example, planning, set_scope
from tests.epic.fake_repo import FakeRepo
from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub
from tests.rescue.sample import back_up, build_app, write_plan
from tests.rescue.watched import ONE, write_app

MESSAGE = "msg_01AbCdEf"

__all__ = ["fake_github", "key"]


def run(command: str, app: Path) -> int:
    """Run a command that only needs the app."""
    return rescue_refactor.main([command, "--app", str(app)])


def say_yes(app: Path) -> None:
    """Show the list, and keep the one yes the way the skill does."""
    assert run("show", app) == 0
    said = ["--folder", str(app), "--message", MESSAGE, "--from", "chat"]
    for step in ("refactor", "epic"):
        assert approvals.main(["record", step, *said]) == 0


def issues_in(app: Path) -> list[dict[str, Any]]:
    """Return every issue's data."""
    held = json.loads(planning(app, "epic.json").read_text(encoding="utf-8"))
    return [issue for epic in held["epics"] for issue in epic["issues"]]


def page(app: Path, name: str) -> str:
    """Return the page of one issue."""
    return planning(app, f"epic/{name}.md").read_text(encoding="utf-8")


def tangle(name: str, ways: int = 12) -> str:
    """Write a TypeScript function with this many ways through it."""
    return f"function {name}(a) {{\n" + "  if (a) { go() }\n" * (ways - 1) + "}\n"


@pytest.fixture(name="kiln", scope="module")
def record_sample(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return the sample app, planned once. No test may change it."""
    folder = tmp_path_factory.mktemp("rescue")
    app, waiting = folder / "app", folder / "waiting"
    app.mkdir()
    build_app(app)
    backup = back_up(app, waiting)
    plan = waiting / "plan.json"
    plan.write_text(write_plan(), encoding="utf-8")
    named = {"app": app, "plan": plan, "folder": waiting, "backup": backup}
    options = [each for name, path in named.items() for each in (f"--{name}", path)]
    assert rescue_repair.main(["record", *map(str, options)]) == 0
    assert run("plan", app) == 0
    return app


# On the sample app


def test_the_planted_tangle_comes_apart_in_small_steps(kiln: Path) -> None:
    """Each step waits for the one before it, and the last one ends at 10."""
    assert [
        (each["id"], each["title"], each["after"], each["goal"].partition(",")[0])
        for each in issues_in(kiln)
    ] == [
        (
            f"E1.{number}",
            f"refactor: untangle handle, step {number} of 3 in main.py",
            after,
            f"At most {ways} ways lead through `handle` in `server/main.py`",
        )
        for number, ways, after in ((1, 24, []), (2, 17, ["E1.1"]), (3, 10, ["E1.2"]))
    ]


def test_an_issue_names_the_visits_that_protect_it(kiln: Path) -> None:
    """Whoever builds it sees what would notice a mistake, and what mustn't change."""
    text = page(kiln, "E1.1")

    start = "go through it, and they fail when it breaks:\n\n~~~text\n"
    visits = text.partition(start)[2].partition("\n~~~")[0].splitlines()
    record = json.loads((kiln / "tests/behavior/behavior.json").read_bytes())
    assert visits == [f"{v['who']}: {v['request']}" for v in record["visits"]]
    assert "- **Must be merged first:** nothing, because this one comes first\n" in text
    assert (
        "- Nothing in `tests/behavior/behavior.json` is changed or taken out, and"
        in text
    )
    assert "none may be changed.\n" in text
    # There's no spec yet, and nothing here is a skeleton.
    assert "SPEC.md" not in text
    assert "thinnest path" not in text
    assert "opens its epic" not in text


def test_the_list_says_what_could_go_wrong_in_words_the_gate_reads(kiln: Path) -> None:
    """A clean-up of a sign-in would otherwise wait for the person each time."""
    risks = dict(read_list(planning(kiln, "RISKS.md").read_text(encoding="utf-8")))

    kinds = ["sign-in", "permissions", "payments", "personal data", "secrets"]
    assert risks == dict.fromkeys(["E1.1", "E1.2", "E1.3"], kinds)
    line = planning(kiln, "EPIC.md").read_text(encoding="utf-8")
    assert "At worst: someone can't sign in, or gets in who shouldn't; someone" in line
    assert "- **E1.3:** Makes the part called “handle” easier to change, step 3" in line


# The yes, and GitHub


def test_one_yes_files_the_whole_list_once(
    fake: FakeGitHub,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """And without it, nothing is filed."""
    app = write_app(tmp_path, [ONE], page_ts=tangle("save", 30))
    repo = FakeRepo(fake)
    monkeypatch.setattr(fake, "answer", repo.answer)
    assert run("plan", app) == 0
    command = ["file", "o/r", "--app", str(app), "--message", MESSAGE]

    assert rescue_refactor.main(command, api=fake.url) == 1
    assert "No refactor yes is recorded" in capsys.readouterr().err
    assert not repo.issues

    say_yes(app)
    repo.hold(app)
    capsys.readouterr()
    assert rescue_refactor.main(command, api=fake.url) == 0
    first = capsys.readouterr().out
    assert rescue_refactor.main(command, api=fake.url) == 0

    assert first == "Filed: E1 (#1), E1.1 (#2), E1.2 (#3), E1.3 (#4).\n"
    assert "Filed before, and left as it is" in capsys.readouterr().out
    # The label for an app's first skeleton isn't one of them.
    assert sorted(repo.labels) == [
        "P2",
        "agent-ready",
        "clean-up",
        "epic",
        "epic:E1",
        "tracer-code",
    ]
    assert [[label["name"] for label in each["labels"]] for each in repo.issues] == [
        ["epic", "epic:E1", "clean-up"],
        *[["agent-ready", "epic:E1", "P2", "clean-up"]] * 3,
    ]


def test_filing_needs_a_key_and_a_repo_that_answers(
    fake: FakeGitHub,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Each one gets a reason of its own."""
    app = write_app(tmp_path, [ONE], page_ts=tangle("save"))
    run("plan", app)
    say_yes(app)
    command = ["file", "o/r", "--app", str(app), "--message", MESSAGE]

    assert rescue_refactor.main(command, api=fake.url) == 3
    assert "o/r" in capsys.readouterr().err

    monkeypatch.delenv("GH_TOKEN")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert rescue_refactor.main(command, api=fake.url) == 1
    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"


def test_a_plan_that_changed_after_the_yes_isnt_filed(
    tmp_path: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The yes was to other words."""
    app = write_app(tmp_path, [ONE], page_ts=tangle("save"))
    run("plan", app)
    say_yes(app)
    change(app, lambda held: held["epics"][0].update(title="Something else"))
    command = ["file", "o/r", "--app", str(app), "--message", MESSAGE]

    assert rescue_refactor.main(command, api=fake.url) == 1

    assert "epic.json changed after the refactor yes" in capsys.readouterr().err


# What no visit protects


def test_an_unwatched_function_gets_a_test_first(tmp_path: Path) -> None:
    """Nothing would say that its clean-up broke something."""
    app = write_app(tmp_path, [ONE], a_ts=tangle("save", 15), b_ts=tangle("load"))

    assert run("plan", app) == 0

    issues = issues_in(app)
    assert [(each["id"], each["title"], each["after"]) for each in issues] == [
        ("E1.1", "test: notice when save breaks in a.ts", []),
        ("E1.2", "refactor: untangle save in a.ts", ["E1.1"]),
        ("E1.3", "test: notice when load breaks in b.ts", ["E1.1"]),
        ("E1.4", "refactor: untangle load in b.ts", ["E1.3"]),
    ]
    # The first test may bring the tool that runs it, and the rest use that one.
    assert [bool(each["risks"]) for each in issues] == [True, False, False, False]
    assert issues[0]["risks"][0]["kinds"] == ["new packages"]
    assert "A copy of the app had it broken on purpose, and no visit in" in (
        page(app, "E1.1")
    )
    assert "Put an error in the first line of the function" in page(app, "E1.1")
    assert "The issue before this one adds the test" in page(app, "E1.2")


def test_code_that_nobody_could_break_says_so(tmp_path: Path) -> None:
    """The next one would look for a visit that was never made."""
    text = "if 1: pass\n" * 15 + "def go(a): return " + "a or " * 12 + "a\n"
    app = write_app(tmp_path, [ONE], tool_py=text)

    run("plan", app)

    outside, _, inside, _ = issues_in(app)
    assert [outside["title"], inside["title"]] == [
        "test: notice when the code outside its functions breaks in tool.py",
        "test: notice when go breaks in tool.py",
    ]
    for issue in (outside, inside):
        assert "Nothing here could break it on purpose, so nobody" in issue["context"]
        assert "broken on purpose, and no visit" not in issue["context"]
    assert outside["examples"].startswith("Change what one part of that code does,")
    assert inside["examples"].startswith("Put an error in the first line")


def test_an_app_with_a_test_tool_needs_no_new_one(tmp_path: Path) -> None:
    """A risk that isn't there would let one in."""
    tools = '{"devDependencies": {"vitest": "^3.0.0"}}'
    app = write_app(tmp_path, [ONE], a_ts=tangle("save"), package_json=tools)

    run("plan", app)

    assert [each["risks"] for each in issues_in(app)] == [[], []]


def test_a_function_without_a_name_is_told_by_its_line(tmp_path: Path) -> None:
    """Its description isn't code, so it doesn't look like any."""
    text = "go(" + tangle("").replace("function (a)", "(a) =>") + ")\n"
    app = write_app(tmp_path, [ONE], a_ts=text)

    run("plan", app)

    goal = "At most 10 ways lead through a function with no name in `a.ts`"
    assert goal in page(app, "E1.2")
    assert "It starts at line 1" in page(app, "E1.2")


# How much goes on one list


@pytest.mark.parametrize(
    ("ways", "targets"),
    [
        (11, [10]),
        (20, [10]),
        (21, [16, 10]),
        (31, [24, 17, 10]),
        (50, [40, 30, 20, 10]),
        (130, [100, 70, 40, 10]),
    ],
)
def test_a_step_stays_small_until_there_would_be_too_many(
    ways: int, targets: list[int]
) -> None:
    """Every one ends where a function is easy to follow."""
    assert list_targets(ways) == targets


def test_a_long_list_stops_and_says_how_much_is_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody can say yes to a hundred issues with their eyes open."""
    text = "".join(tangle(f"part{number}") for number in range(12))
    app = write_app(tmp_path, [ONE], a_ts=text)

    assert run("plan", app) == 0

    assert len(issues_in(app)) == MOST
    folder = planning(app, "epic")
    assert capsys.readouterr().out == (
        f"Wrote 20 issues for epic E1, in {folder}. The first one is E1.1. 2 tangled "
        "functions more can't fit on one list. Plan again for those when this epic is "
        "finished.\n"
    )


def test_an_app_with_nothing_tangled_gets_no_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty list would still ask for a yes."""
    app = write_app(tmp_path, [ONE])

    assert run("plan", app) == 1

    assert "Nothing is over 10" in capsys.readouterr().err
    assert not (app / "docs").exists()


# Beside the rest of the app's plan


def test_a_new_plan_takes_the_place_of_one_that_nobody_agreed_to(
    tmp_path: Path,
) -> None:
    """After the yes, its issues may be on GitHub, so their IDs stay taken."""
    app = write_app(tmp_path, [ONE], a_ts=tangle("save"))
    for _ in range(2):
        assert run("plan", app) == 0
    assert [epic.id for epic in read_epics(app)] == ["E1"]

    say_yes(app)
    assert run("plan", app) == 0

    assert [epic.id for epic in read_epics(app)] == ["E1", "E2"]
    assert issues_in(app)[-1]["id"] == "E2.2"


def test_a_plan_that_changed_after_the_yes_makes_room_too(tmp_path: Path) -> None:
    """Nobody agreed to what's in it now, and it can't be filed."""
    app = write_app(tmp_path, [ONE], a_ts=tangle("save"))
    run("plan", app)
    say_yes(app)
    change(app, lambda held: held["epics"][0].update(title="Something else"))

    assert run("plan", app) == 0

    assert [epic.title for epic in read_epics(app)] == ["Untangle the code"]


def test_new_features_dont_wait_for_the_clean_up(tmp_path: Path) -> None:
    """The scope has nothing to say about a refactor, and the plan still holds."""
    app = write_app(tmp_path, [ONE], a_ts=tangle("save"))
    run("plan", app)
    (app / "page").mkdir()
    (app / "server").mkdir()
    for name in ("page/index.html", "server/main.py"):
        (app / name).write_text("", encoding="utf-8")
    (app / ".git").mkdir()
    spec = json.dumps(example("write-spec/references/spec-data.md"))
    planning(app, "spec.json").write_text(spec, encoding="utf-8")
    set_scope(app)
    text = json.dumps(example("file-epic/references/epic-data.md")["epics"])
    features = json.loads(text.replace('"E2', '"E3').replace('"E1', '"E2'))
    change(app, lambda held: held["epics"].extend(features))
    # The clean-up is finished, and it moved everything out of this file.
    (app / "a.ts").unlink()

    assert file_epic.main(["write", "--folder", str(app)]) == 0

    waits = {i.id: i.waits_for for epic in read_epics(app) for i in epic.issues}
    assert waits == {
        "E1.1": (),
        "E1.2": ("E1.1",),
        "E2.1": (),
        "E2.2": ("E2.1",),
        "E3.1": ("E2.1", "E2.2"),
    }
