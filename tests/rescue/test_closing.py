"""A leak counts as closed when the check that found it says so, and not before."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from shutil import copytree
from typing import Any

import pytest
import rescue_repair
from goblin.rescue.checks.leaks import KINDS, write_data, write_page
from goblin.rescue.checks.registry_pages import HOLES_ON_NPM
from goblin.rescue.checks.result import Leak, Result
from goblin.rescue.repair.closing import HOW, OUTSIDE_THE_CODE
from goblin.rescue.repair.keys import KEY_KINDS

from tests.rescue.sample import (
    back_up,
    build_app,
    close_door,
    commit,
    git,
    list_leaks,
    no_answer,
    reword,
    run_backend,
    say_yes,
    write_plan,
)

SERVER = "server/main.py"
HOLES = "docs/goblin/holes.json"
RECORD = "tests/behavior/behavior.json"
Printed = pytest.CaptureFixture[str]


@dataclass
class Rescue:
    """A sample app on a branch for repairs, whose list of leaks has a yes."""

    app: Path
    waiting: Path
    printed: Printed
    fetch: Callable[..., Any] = field(default=no_answer)

    def run(self, command: str, *more: str) -> tuple[int, str]:
        """Run a command of the repair, and return its number and its words."""
        options = [command, "--folder", str(self.waiting), *more]
        code = rescue_repair.main(options, fetch=self.fetch)
        said = self.printed.readouterr()
        return code, said.err if code else said.out

    def begin(self, number: int) -> tuple[int, str]:
        """Say that a change begins."""
        app = ["--app", str(self.app), "--yes", "msg_1"]
        backup = ["--backup", str(self.waiting / "kiln.zip")]
        return self.run("begin", str(number), *app, *backup)

    def finish(self, number: int, *more: str) -> tuple[int, str]:
        """Say that the change is committed."""
        app = ["--app", str(self.app), "--yes", "msg_1"]
        plan = ["--plan", str(self.waiting / "plan.json")]
        return self.run("finish", str(number), *app, *plan, *more)

    def leave_out(self, *numbers: int) -> None:
        """Let the yes cover all but these."""
        but = [word for number in numbers for word in ("--but", str(number))]
        assert self.run("agree", "--yes", "msg_1", *but)[0] == 0

    def change(self, number: int, before: str, after: str, name: str = SERVER) -> None:
        """Begin on a leak, and commit a change of the code."""
        assert self.begin(number)[0] == 0
        reword(self.app, name, before, after)
        commit(self.app, "A change")


def list_all(app: Path, waiting: Path) -> None:
    """Make the whole list of leaks, with a running copy to try."""
    plan = waiting / "plan.json"
    plan.write_text(write_plan(), encoding="utf-8")
    with run_backend(app) as backend:
        address = f"http://localhost:{backend.port}"
        list_leaks(app, waiting, "--address", address, "--plan", str(plan))


@pytest.fixture(name="ready", scope="session")
def prepare_rescue(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return the sample app and its waiting folder, ready for the first change."""
    home = tmp_path_factory.mktemp("rescue")
    app, waiting = home / "kiln", home / "waiting"
    app.mkdir()
    build_app(app)
    (app / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    git(app, "switch", "--quiet", "--create", "rescue/repairs")
    given = {"app": app, "backup": back_up(app, waiting), "folder": waiting}
    list_all(app, waiting)
    given["plan"] = waiting / "plan.json"
    options = [
        word for name, path in given.items() for word in (f"--{name}", str(path))
    ]
    assert not rescue_repair.main(["record", *options])
    yes = ["--folder", str(waiting), "--yes", say_yes(waiting)]
    assert not rescue_repair.main(["agree", *yes])
    commit(app, "Write down what the app does")
    return home


@pytest.fixture(name="rescue")
def start_rescue(ready: Path, tmp_path: Path, capsys: Printed) -> Rescue:
    """Return a copy of the prepared app that a test can change."""
    home = Path(copytree(ready, tmp_path / "rescue"))
    return Rescue(home / "kiln", home / "waiting", capsys)


def list_open(rescue: Rescue) -> list[str]:
    """Return what's still open, as who can do what."""
    holes = json.loads((rescue.waiting / HOLES).read_text(encoding="utf-8"))
    return [f"{hole['who']}: {hole['request']}" for hole in holes]


def test_each_leak_is_closed_with_its_way_back(rescue: Rescue) -> None:
    """The app does what it did after every one, and then each lock is a test."""
    assert len(list_open(rescue)) == 4
    for left, number in ((3, 2), (2, 3), (1, 4), (0, 5)):
        code, said = rescue.begin(number)
        assert (code, said.split(":")[0]) == (0, f"Number {number}")
        assert "**What it could break:**" in said
        assert "**How to undo it:** Put the old rule back." in said
        start = git(rescue.app, "rev-parse", "--short=7", "HEAD").strip()
        close_door(rescue.app, number)
        commit(rescue.app, "Close one leak")
        end = git(rescue.app, "rev-parse", "--short=7", "HEAD").strip()

        code, said = rescue.finish(number)

        assert (code, said) == (
            0,
            f"Number {number} is closed. The check that found it doesn't find it any "
            "more, and the app does what it did before.\n\nThe lock is a test now, in "
            "tests/behavior. Commit that with the change.\n\n**How to undo it:** "
            f"Revert the pull request, or the commits from {start} to {end}.\n",
        )
        assert len(list_open(rescue)) == left
        assert git(rescue.app, "status", "--porcelain").strip() == f"M {RECORD}"
        commit(rescue.app, "Keep it closed")

    visits = json.loads((rescue.app / RECORD).read_text(encoding="utf-8"))["visits"]
    locked = {f"{v['who']}: {v['request']}" for v in visits if v["gets"] == "nothing"}
    assert {
        "a stranger: GET /api/tables/members",
        "a stranger: GET /api/tables/messages",
        "a member: GET /api/bookings/2",
        "a member: POST /api/classes/1/cancel",
    } <= locked


def test_the_undo_works(rescue: Rescue) -> None:
    """The way back leads to the app as it was."""
    before = (rescue.app / SERVER).read_bytes()
    rescue.begin(2)
    close_door(rescue.app, 2)
    commit(rescue.app, "Close one leak")
    assert rescue.finish(2)[0] == 0
    git(rescue.app, "checkout", "--quiet", ".")

    git(rescue.app, "revert", "--no-edit", "HEAD")

    assert (rescue.app / SERVER).read_bytes() == before


def test_a_leak_that_was_left_out_waits(rescue: Rescue) -> None:
    """Closing it could break something that the person knows about."""
    rescue.leave_out(4)

    code, said = rescue.begin(4)
    assert (code, said[:36]) == (1, "The person left number 4 out, so it ")

    rescue.begin(2)
    close_door(rescue.app, 2)
    close_door(rescue.app, 4)
    commit(rescue.app, "Close two")
    assert rescue.finish(2) == (
        1,
        "The change closes number 4 too, and the person left that out. Take it out of "
        "the change, or ask about it by itself.\n",
    )
    close = rescue.app / SERVER
    text = close.read_text(encoding="utf-8")
    cancel = 'cancelled = 1 where id = ?", parts[2:3])'
    start = text.index('if user and user["role"] == "admin":', text.index("POST"))
    assert cancel in text[start:]
    close.write_text(
        text[:start] + text[start:].replace(' and user["role"] == "admin"', "", 1),
        encoding="utf-8",
    )
    commit(rescue.app, "Leave the other one")
    assert rescue.finish(2)[0] == 0


def test_a_change_that_closes_nothing_is_noticed(rescue: Rescue) -> None:
    """Hiding the list on the page would look like a repair."""
    rescue.change(2, "Kiln Club's backend.", "The backend of Kiln Club.")

    code, said = rescue.finish(2)

    assert code == 1
    assert said.startswith("It's still open: Anyone can, without signing in, read the ")
    assert len(list_open(rescue)) == 4


def test_a_change_that_breaks_the_app_is_noticed(rescue: Rescue) -> None:
    """Closing the door on everyone is easy."""
    rescue.change(5, "if found:", "if False:")

    code, said = rescue.finish(5)

    assert code == 1
    assert said == (
        "The app does something else than before, so stop here:\n"
        "- a member: GET /api/bookings/1 answered 404, and it used to answer 200.\n"
        "- another member: GET /api/bookings/2 answered 404, and it used to answer "
        "200.\n"
    )


def test_a_door_that_is_half_closed_is_a_question(rescue: Rescue) -> None:
    """Members may be meant to see each other. Only the person knows."""
    rescue.change(
        2,
        'return 200, rows("select id, name, phone, role from members")',
        'return (200, rows("select id, name, phone, role from members")) if user else '
        '(401, {"error": "sign in first"})',
    )

    code, said = rescue.finish(2)

    assert code == 0
    assert (
        "\n\nStrangers are out. This is still true, so ask the person whether it's "
        "meant: Anyone who signs in can read the members table. It gave 3 rows" in said
    )
    assert "a member: GET /api/tables/members" in list_open(rescue)


def test_a_door_that_stopped_working_isnt_closed(rescue: Rescue) -> None:
    """Nobody learns from an error whether the lock holds."""
    rescue.change(
        3,
        'return 200, rows("select * from messages")',
        'return 500, {"error": "oops"}',
    )

    code, said = rescue.finish(3)

    assert code == 1
    assert said.startswith("It isn't clear whether it's closed: The messages table: As")


def test_a_plan_that_leaves_the_leak_out_proves_nothing(rescue: Rescue) -> None:
    """The check has to try the same thing again."""
    rescue.begin(5)
    close_door(rescue.app, 5)
    commit(rescue.app, "Close it")
    plan = rescue.waiting / "plan.json"
    plan.write_text(write_plan(records={}), encoding="utf-8")

    assert rescue.finish(5) == (
        1,
        "It isn't clear whether it's closed: The plan doesn't try it\n",
    )


def test_one_leak_at_a_time(rescue: Rescue) -> None:
    """Two changes at once can't be undone one by one."""
    assert rescue.finish(2)[1].startswith("Number 2 isn't begun.")
    assert rescue.begin(2)[0] == 0
    assert rescue.begin(2)[0] == 0
    assert rescue.begin(3) == (
        1,
        "Number 2 is begun and not finished. Finish it first, or drop it.\n",
    )
    assert rescue.finish(3)[1].startswith("Number 3 isn't begun.")

    assert rescue.run("drop", "3")[0] == 1
    code, said = rescue.run("drop", "2")
    assert (code, said[:27]) == (0, "Number 2 is open, as it was")
    assert rescue.finish(2)[1].startswith("Number 2 isn't begun.")
    assert rescue.begin(3)[0] == 0


def test_a_key_has_an_order_of_its_own(rescue: Rescue) -> None:
    """Taking it out of the code first would stop the app."""
    assert rescue.begin(1) == (
        1,
        "Number 1 is a key, so replace it with: key 1.\n",
    )


def test_what_isnt_committed_stops_it(rescue: Rescue) -> None:
    """It would be missing from the pull request, or be there by mistake."""
    unsaved = (
        "{} isn't committed. Commit it, put it away, or let git ignore it when running "
        "the app made it.\n"
    )
    (rescue.app / "my notes.md").write_text("mine", encoding="utf-8")
    assert rescue.begin(2) == (1, unsaved.format("my notes.md"))
    commit(rescue.app, "Notes")
    assert rescue.begin(2)[0] == 0
    assert rescue.finish(2) == (1, "Nothing was committed since number 2 began.\n")

    close_door(rescue.app, 2)
    assert rescue.finish(2) == (1, unsaved.format(SERVER))


def test_nothing_begins_on_the_main_branch(rescue: Rescue) -> None:
    """People use what's on it."""
    git(rescue.app, "switch", "--quiet", "main")
    assert rescue.begin(2)[1].startswith("You're on main.")


def test_an_app_that_changed_since_is_settled_first(rescue: Rescue) -> None:
    """The next repair would be blamed for it."""
    (rescue.app / "server" / "schema.sql").write_text("", encoding="utf-8")
    commit(rescue.app, "Break it")

    assert rescue.begin(2)[1].startswith("The app does something else than before, so")


def test_another_branch_isnt_the_change(rescue: Rescue) -> None:
    """The commits since then can't be counted there."""
    rescue.change(2, "Kiln Club's backend.", "The backend.")
    rescue.begin(2)
    git(rescue.app, "switch", "--quiet", "--create", "other", "HEAD~1")

    assert rescue.finish(2)[1].startswith("This branch doesn't hold the place where")


def test_the_record_isnt_changed_to_fit(rescue: Rescue) -> None:
    """Every repair would pass."""
    rescue.change(2, "Ana", "Ann", RECORD)

    assert rescue.finish(2)[1].startswith("The change also edits tests/behavior/behav")


def test_a_change_of_the_database_says_its_own_undo(rescue: Rescue) -> None:
    """Reverting the code leaves the database as it is."""
    rescue.begin(2)
    close_door(rescue.app, 2)
    schema = rescue.app / "server" / "schema.sql"
    schema.write_text(schema.read_text(encoding="utf-8") + "-- locked\n", "utf-8")
    commit(rescue.app, "Close it in the database")

    code, said = rescue.finish(2)
    assert code == 1
    assert said.startswith(
        "This changes something outside the code: server/schema.sql. Reverting"
    )

    code, said = rescue.finish(2, "--undo", "Run undo.sql on the database.")
    assert code == 0
    assert said.endswith(". Run undo.sql on the database.\n")


@pytest.mark.parametrize(
    "name",
    [
        "database.rules.json",
        "firestore.rules",
        "db/migrate/1_add.rb",
        "alembic/versions/1_add.py",
        "server/migrations/1_add.py",
        "schema.prisma",
        "supabase/config.toml",
    ],
)
def test_a_file_of_the_database_is_known_by_its_name(name: str) -> None:
    """Each kind of database keeps its rules and its changes somewhere else."""
    assert OUTSIDE_THE_CODE.fullmatch(name)


@pytest.mark.parametrize("name", ["src/rules.ts", "docs/versions/1.md", "migrate.py"])
def test_the_code_itself_can_be_reverted(name: str) -> None:
    """Asking for another way back would only hold people up."""
    assert not OUTSIDE_THE_CODE.fullmatch(name)


def test_a_leak_found_by_trying_needs_the_plan(rescue: Rescue) -> None:
    """Reading the code can't show that a door is closed."""
    options = ["--app", str(rescue.app), "--yes", "msg_1"]
    rescue.begin(2)

    code, said = rescue.run("finish", "2", *options)

    assert (code, said[:28]) == (1, "Give the plan with --plan. T")


def test_every_kind_of_leak_says_how_to_close_it() -> None:
    """A new kind in the audit needs a way to close it here."""
    assert HOW.keys() | {*KEY_KINDS} == KINDS.keys()


# Packages: a made-up registry that knows one hole.
GLAZE = Leak(
    "published hole",
    "glaze 1.0.0 has a published hole, rated up to high. Version 1.0.1 closes what's "
    "known.",
    "package.json, line 5",
)
MISSING = Leak(
    "made-up package",
    "npm has no package called pot-shine. Anyone could take that name and put their "
    "own code into the app.",
    "package.json, line 6",
)


def answer_as_npm(url: str, body: Any = None) -> Any:
    """Answer as the registries would about the packages of this test."""
    if url == HOLES_ON_NPM:
        hole = {"severity": "high", "vulnerable_versions": "<1.0.1"}
        return {"glaze": [hole]} if body.get("glaze") == ["1.0.0"] else {}
    if "pot-shine" in url:
        return None
    given: dict[str, Any] = {"license": "MIT"}
    return given | {"info": given}


@pytest.fixture(name="packages")
def list_packages(rescue: Rescue) -> Rescue:
    """Put two bad packages on the list, and say yes to it."""
    reword(
        rescue.app,
        "package.json",
        '"react": "18.3.1"',
        '"glaze": "1.0.0",\n    "pot-shine": "2.0.0",\n    "react": "18.3.1"',
    )
    commit(rescue.app, "Two packages")
    home = rescue.waiting / "docs" / "goblin"
    result = Result(leaks=[GLAZE, MISSING])
    (home / "LEAKS.md").write_text(write_page(result), encoding="utf-8")
    (home / "audit.json").write_text(write_data(result), encoding="utf-8")
    say_yes(rescue.waiting)
    rescue.leave_out()
    rescue.fetch = answer_as_npm
    return rescue


def test_a_package_is_closed_when_the_registry_says_so(packages: Rescue) -> None:
    """Each one is a change of its own, and needs no plan."""
    assert "Move to the version that closes it" in packages.begin(2)[1]
    reword(packages.app, "package.json", '"glaze": "1.0.0"', '"glaze": "1.0.1"')
    commit(packages.app, "Newer glaze")
    app = ["--app", str(packages.app), "--yes", "msg_1"]
    code, said = packages.run("finish", "2", *app)
    assert code == 0, said
    assert "The lock is a test now" not in said

    packages.change(1, '"pot-shine": "2.0.0",\n    ', "", "package.json")
    code, said = packages.run("finish", "1", *app)
    assert code == 0, said


def test_a_package_that_is_still_there_is_still_open(packages: Rescue) -> None:
    """Another version of a name that doesn't exist changes nothing."""
    packages.change(1, '"pot-shine": "2.0.0"', '"pot-shine": "3.0.0"', "package.json")

    code, said = packages.finish(1)

    assert (code, said) == (1, f"It's still open: {MISSING.what}\n")


def test_a_registry_that_doesnt_answer_proves_nothing(packages: Rescue) -> None:
    """Silence isn't a clean answer."""
    packages.change(2, '"glaze": "1.0.0"', '"glaze": "1.0.1"', "package.json")
    packages.fetch = no_answer

    code, said = packages.finish(2)

    assert code == 1
    assert said.startswith("It isn't clear whether it's closed: npm couldn't be asked")


def test_a_version_that_isnt_exact_proves_nothing(packages: Rescue) -> None:
    """It could still be the one with the hole."""
    packages.change(2, '"glaze": "1.0.0"', '"glaze": "^1.0.0"', "package.json")

    code, said = packages.finish(2)

    assert code == 1
    assert said.startswith("It isn't clear whether it's closed: No exact version")


def test_a_package_that_was_left_out_stays(packages: Rescue) -> None:
    """The person may still be asking around about it."""
    packages.leave_out(1)
    packages.begin(2)
    reword(packages.app, "package.json", '"glaze": "1.0.0"', '"glaze": "1.0.1"')
    reword(packages.app, "package.json", '"pot-shine": "2.0.0",\n    ', "")
    commit(packages.app, "Both")

    code, said = packages.finish(2)

    assert (code, said[:33]) == (1, "The change closes number 1 too, a")
