"""The list puts the worst leak first, and closes nothing before the yes."""

import json
import re
import shlex
from pathlib import Path
from typing import Any

import approvals
import pytest
import rescue_audit
from goblin.rescue.checks.leaks import rank, write_page
from goblin.rescue.checks.plan import read_plan
from goblin.rescue.checks.result import Leak, Result
from goblin.safety.registries import SILENT, NoAnswerError

from tests.rescue.sample import ANSWERS, Backend, build_app, git

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "rescue-audit"
PLANTED = [
    "PAYMENTS_SECRET_KEY",
    "Anyone can, without signing in, read the members table.",
    "Anyone can, without signing in, read the messages table.",
    "Anyone who signs in can do what only an admin should",
    "Anyone who signs in can get at someone else's record",
    "DATABASE_URL",
    "RESEND_API_KEY",
    "WRITING_HELPER_KEY",
]


def no_answer(_url: str, _body: object = None) -> Any:
    """Stand in for registries that can't be reached."""
    raise NoAnswerError(SILENT)


@pytest.fixture(name="waiting")
def make_waiting_folder(tmp_path: Path) -> Path:
    """Return the folder where the app's plan waits."""
    folder = tmp_path / "waiting"
    folder.mkdir()
    return folder


@pytest.fixture(name="plan")
def write_plan(tmp_path: Path) -> Path:
    """Write what to try on the sample app."""
    record, action = (each["request"] for each in ANSWERS["missing_checks"])
    names = ANSWERS["parts"]["tables"]
    held = {
        "data": "made up",
        "accounts": {n: {"X-Token": t} for n, t in ANSWERS["accounts"].items()},
        "tables": {name: f"GET /api/tables/{name}" for name in names},
        "public": ["classes"],
        "records": {record: "another member"},
        "admin": [action],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(held), encoding="utf-8")
    return path


def run(app: Path, waiting: Path, *more: str) -> int:
    """List what's exposed in an app."""
    return rescue_audit.main(
        ["--app", str(app), "--folder", str(waiting), *more], no_answer
    )


def read(waiting: Path, name: str = "LEAKS.md") -> str:
    """Return a file that the command left in the waiting folder."""
    return (waiting / "docs" / "goblin" / name).read_text(encoding="utf-8")


def test_every_planted_leak_is_listed_with_the_worst_first(
    app: Path,
    backend: Backend,
    waiting: Path,
    plan: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The order is the harm, and each one has a number."""
    address = f"http://localhost:{backend.port}"

    assert run(app, waiting, "--address", address, "--plan", str(plan)) == 0

    page = read(waiting)
    assert json.loads(read(waiting, "audit.json"))["checked"][-1] == (
        "Who can open 5 tables, 1 records and 1 admin requests, on a copy with made-up "
        "data."
    )
    assert capsys.readouterr().out == page
    listed = re.findall(r"^(\d+)\. (.+?) Where: (.+)\.$", page, re.MULTILINE)
    assert [int(number) for number, _, _ in listed] == [1, 2, 3, 4, 5, 6, 7, 8]
    for (_, what, _), planted in zip(listed, PLANTED, strict=True):
        assert what.startswith(planted)


def test_nothing_in_the_app_changes(app: Path, waiting: Path) -> None:
    """Closing comes after the yes, and in another step."""
    before = git(app, "status", "--porcelain", "--ignored")

    assert run(app, waiting) == 0

    assert git(app, "status", "--porcelain", "--ignored") == before
    assert "**Nothing has been closed or changed.**" in read(waiting)


def test_the_yes_covers_the_list_that_was_shown(
    app: Path, waiting: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A list that changed since is a new question."""
    run(app, waiting)
    say = ["--folder", str(waiting)]
    chat = ["--message", "cmsg_1", "--from", "chat"]

    assert approvals.main(["record", "leaks", *say, *chat]) == 1
    assert approvals.main(["ask", "leaks", *say, "--file", "LEAKS.md"]) == 0
    assert approvals.main(["record", "leaks", *say, *chat]) == 0
    held = ["check", "leaks", *say, "--message", "cmsg_1"]
    assert approvals.main(held) == 0

    path = waiting / "docs" / "goblin" / "LEAKS.md"
    path.write_text(read(waiting) + "9. One more.\n", encoding="utf-8")
    capsys.readouterr()
    assert approvals.main(held) == 1
    assert "LEAKS.md changed after the leaks yes" in capsys.readouterr().err


def test_every_kind_says_what_it_could_break_and_how_to_undo_it() -> None:
    """The whole page is kept beside this test, so a person can read it as it is."""
    kinds = [
        "published hole",
        "made-up package",
        "key in the history",
        "key in the code",
        "open record",
        "open admin action",
        "open table",
        "key that visitors download",
    ]
    leaks = [Leak(kind, f"This is a {kind}.", "a.py, line 1") for kind in kinds]
    expected = Path(__file__).with_name("every_kind_of_leak.md")

    page = write_page(Result(leaks=leaks, unsure=["Is the timetable public?"]))

    assert page == expected.read_text(encoding="utf-8")


def test_what_anyone_can_do_comes_before_what_a_member_can() -> None:
    """More people can use it."""
    member = Leak("open table", "Anyone who signs in can read it.", "")
    anyone = Leak("open table", "Anyone can, without signing in, read it.", "")

    assert rank([member, anyone]) == [anyone, member]


def test_one_leak_is_one_thing() -> None:
    """The first line is what the person reads."""
    page = write_page(Result(leaks=[Leak("published hole", "Old glaze.", "a.txt")]))

    assert "\n\n1 thing in this app can hurt it" in page
    assert "Not settled" not in page


def test_a_list_with_nothing_on_it_promises_nothing() -> None:
    """Not finding a hole doesn't show that there's none."""
    page = write_page(Result(unsure=["Ask about glaze."]))

    assert "Nothing was found in what was looked at." in page
    assert "doesn't show that there's nothing to find" in page
    assert page.endswith("- Ask about glaze.\n")
    assert "Nothing has been closed" not in page


def test_what_couldnt_be_checked_is_on_the_list(app: Path, waiting: Path) -> None:
    """No copy ran, and no registry answered."""
    run(app, waiting)

    _, unsettled = read(waiting).split("## Not settled\n")
    assert "- Nobody tried who can open the tables, because no copy" in unsettled
    assert "- npm couldn't be asked about @stripe/stripe-js, react, " in unsettled
    assert "- Not looked at: Folders of other people's code" in unsettled


def test_the_same_facts_are_kept_as_data(app: Path, waiting: Path) -> None:
    """The report and the repair read them, in the order of the list."""
    run(app, waiting)

    held = json.loads(read(waiting, "audit.json"))
    assert list(held) == ["checked", "leaks", "fine", "unsure"]
    assert held["checked"] == [
        "Keys, in 9 files, in their history and in what visitors download.",
        "4 packages from npm: whether they exist, their names, their licenses and "
        "their published holes.",
        "2 packages from PyPI: whether they exist, their names, their licenses and "
        "their published holes.",
    ]
    assert [leak["what"].split()[0] for leak in held["leaks"]] == [
        "PAYMENTS_SECRET_KEY",
        "DATABASE_URL",
        "RESEND_API_KEY",
        "WRITING_HELPER_KEY",
    ]
    assert held["leaks"][0]["kind"] == "key that visitors download"
    assert held["fine"] == ["PAYMENTS_PUBLIC_KEY is made to be public."]


def test_the_list_stays_out_of_the_app(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its repo may be public, and the list names every hole."""
    app = build_app(tmp_path)

    assert run(app, app / "plans") == 1
    assert "Keep the list outside the app's folder." in capsys.readouterr().err
    assert not (app / "plans").exists()


@pytest.mark.parametrize("only", [["--address", "http://localhost"], ["--plan", "p"]])
def test_the_address_and_the_plan_go_together(
    app: Path, waiting: Path, only: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """One without the other would leave the copy untried in silence."""
    with pytest.raises(SystemExit) as stopped:
        run(app, waiting, *only)

    assert stopped.value.code == 2
    assert "--address and --plan go together" in capsys.readouterr().err


def test_a_live_address_is_refused(
    app: Path, waiting: Path, plan: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing is saved either, since nothing was tried."""
    site = "https://api.kiln-club.example"

    assert run(app, waiting, "--address", site, "--plan", str(plan)) == 1
    assert "A live site is never tried." in capsys.readouterr().err
    assert not (waiting / "docs").exists()


def test_an_app_that_isnt_there_is_said(
    waiting: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong path isn't a clean app."""
    assert run(waiting / "nowhere", waiting / "plans") == 1
    assert "nowhere" in capsys.readouterr().err


def read_guide() -> str:
    """Return the page that says how to do this."""
    return (SKILL / "references" / "leaks.md").read_text(encoding="utf-8")


def test_the_commands_on_the_page_are_ones_the_script_takes() -> None:
    """A renamed option would stop the audit halfway."""
    commands = re.findall(r"rescue_audit\.py\" (.+)", read_guide())
    parser = rescue_audit.build_parser()

    first, second = (parser.parse_args(shlex.split(each)) for each in commands)

    assert first.address is None
    assert second.address == "http://localhost:8000"
    assert second.plan.name == "plan.json"
    assert first.app == second.app
    assert not first.folder.is_relative_to(first.app)


def test_the_plan_on_the_page_can_be_read() -> None:
    """People copy the example."""
    (example,) = re.findall(r"```json\n(.*?)```", read_guide(), re.DOTALL)

    plan = read_plan(example)

    assert set(plan.accounts) == {"a member", "another member", "an admin"}
    assert plan.public < plan.tables.keys()
    assert plan.records
    assert plan.admin


def test_the_page_holds_the_two_promises() -> None:
    """They're what lets a person hand over their app."""
    guide = read_guide()

    assert "Nobody tries a key that was found" in guide
    assert "nobody tries anything on the live site or the real database" in guide
    assert "**Nothing is closed before that yes.**" in guide
    assert "ask leaks --folder path/to/the/waiting/folder --file LEAKS.md" in guide


def test_the_skill_leads_to_the_page_after_the_backup() -> None:
    """The backup is what makes a repair possible to undo."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    assert skill.index("## 5. Back it up") < skill.index("(references/leaks.md)")
    assert "With the backup proved" in skill
