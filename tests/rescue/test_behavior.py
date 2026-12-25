"""What an app does today is written down, and a hole never counts as right."""

import json
import subprocess  # nosec B404 - runs the script that was written into a made-up app
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from goblin.rescue.checks.plan import PlanError
from goblin.rescue.repair.behavior import BehaviorError, check, record
from goblin.rescue.repair.replay import CHANGES

from tests.rescue.sample import build_app, write_plan

HOLES = [
    "a stranger: GET /api/tables/members",
    "a stranger: GET /api/tables/messages",
    "a member: GET /api/bookings/2",
    "a member: POST /api/classes/1/cancel",
]
SERVER = "server/main.py"


@pytest.fixture(name="kiln")
def build_own_sample(tmp_path: Path) -> Path:
    """Return a sample app that a test can change."""
    folder = tmp_path / "kiln"
    folder.mkdir()
    return build_app(folder)


@pytest.fixture(name="small")
def build_small(tmp_path: Path) -> Path:
    """Return the small app."""
    folder = tmp_path / "small"
    folder.mkdir()
    code = Path(__file__).with_name("small_app.py").read_bytes()
    (folder / "app.py").write_bytes(code)
    return folder


def small_plan(*visits: dict[str, str], **parts: Any) -> str:
    """Write a plan for the small app."""
    start = {"run": ["python3", "app.py", "{port}"]}
    accounts = {"a member": {"X-Name": "Ana"}, "an admin": {"X-Name": "Cleo"}}
    plan = {"data": "made up", "accounts": accounts, "start": start}
    return json.dumps(plan | {"visits": visits} | parts)


def read_record(app: Path) -> dict[str, Any]:
    """Return what was written into an app."""
    held = (app / "tests" / "behavior" / "behavior.json").read_text(encoding="utf-8")
    return dict(json.loads(held))


def list_visits(app: Path) -> list[str]:
    """Name the visits that were written down, in their order."""
    return [f"{each['who']}: {each['request']}" for each in read_record(app)["visits"]]


def change_record(app: Path, change: Callable[[dict[str, Any]], object]) -> None:
    """Edit what was written into an app."""
    held = read_record(app)
    change(held)
    path = app / "tests" / "behavior" / "behavior.json"
    path.write_text(json.dumps(held), encoding="utf-8")


def reword(app: Path, before: str, after: str, name: str = SERVER) -> None:
    """Change an app's code in one place."""
    path = app / name
    text = path.read_text(encoding="utf-8")
    assert text.count(before) == 1
    path.write_text(text.replace(before, after), encoding="utf-8")


def close_members(app: Path) -> None:
    """Let only an admin read the members, the way a repair would."""
    reword(
        app,
        'return 200, rows("select id, name, phone, role from members")',
        'return (200, rows("select id, name, phone, role from members")) if user and '
        'user["role"] == "admin" else (401, {"error": "only an admin"})',
    )


def run_script(app: Path) -> tuple[int, str, str]:
    """Run the check the way the app's own checks would, without the plugin."""
    done = subprocess.run(  # nosec B603 B607 - a fixed command on a made-up app
        ["python3", "tests/behavior/check_behavior.py"],
        cwd=app,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode, done.stdout, done.stderr


def test_a_broken_booking_flow_fails_and_a_closed_table_doesnt(kiln: Path) -> None:
    """The one is a repair gone wrong, and the other is the repair."""
    record(kiln, write_plan())
    assert run_script(kiln) == (0, "All 21 visits went as they did before.\n", "")

    close_members(kiln)
    assert run_script(kiln)[0] == 0

    reword(
        kiln,
        "select * from bookings where id = ?",
        "select id from bookings where id = ?",
    )
    code, said, _ = run_script(kiln)
    assert code == 1
    assert said == (
        "The app does something else than before:\n"
        "- a member: GET /api/bookings/1 has something else in it now, at member_id.\n"
        "- another member: GET /api/bookings/2 has something else in it now, at "
        "member_id.\n"
    )
    assert [f"- {change}" for change in check(kiln)] == said.splitlines()[1:]


def test_a_hole_is_written_down_as_a_hole(kiln: Path) -> None:
    """Nothing in the app says that it's right, or where it is."""
    found = record(kiln, write_plan())

    assert [str(hole) for hole in found.holes] == HOLES
    assert found.holes[next(iter(found.holes))].startswith("Anyone can, without")
    written = list_visits(kiln)
    assert not {*written} & {*HOLES}
    # An owner still gets their own record, and an admin still does an admin's job.
    assert "another member: GET /api/bookings/2" in written
    assert "an admin: POST /api/classes/1/cancel" in written
    assert "a stranger: GET /api/bookings/2" in written
    assert found.unsure == [
        "Nobody is written down as someone who may use GET /api/tables/messages, "
        "because it's open to people who shouldn't. Ask who needs it, and add them to "
        "visits."
    ]


def test_an_admin_acts_before_the_others_are_turned_away(kiln: Path) -> None:
    """What a hole lets someone do can't change what the rest get."""
    record(kiln, write_plan())

    assert list_visits(kiln)[-5:] == [
        "an admin: POST /api/classes/1/cancel",
        "an admin: POST /api/classes/1/reopen",
        "a stranger: POST /api/classes/1/cancel",
        "a stranger: POST /api/classes/1/reopen",
        "a member: POST /api/classes/1/reopen",
    ]


def test_a_closed_hole_stays_closed(kiln: Path) -> None:
    """Writing it down again adds the locks, and keeps every answer from before."""
    record(kiln, write_plan())
    before = {json.dumps(visit) for visit in read_record(kiln)["visits"]}
    close_members(kiln)

    found = record(kiln, write_plan())

    assert [str(hole) for hole in found.holes] == HOLES[1:]
    after = read_record(kiln)["visits"]
    assert before <= {json.dumps(visit) for visit in after}
    lock = {
        "who": "a stranger",
        "request": "GET /api/tables/members",
        "gets": "nothing",
    }
    assert lock in after
    reword(kiln, 'user["role"] == "admin" else (401', "True else (401")
    reword(kiln, 'from members")) if user and', 'from members")) if True and')
    assert check(kiln) == [
        "a stranger: GET /api/tables/members got something, and this person isn't "
        "meant to.",
        "a member: GET /api/tables/members got something, and this person isn't "
        "meant to.",
        "another member: GET /api/tables/members got something, and this person isn't "
        "meant to.",
    ]


def test_visits_go_in_their_order(small: Path) -> None:
    """Someone books a place, and then sees it."""
    visits = [
        {"a member": "GET /booked"},
        {"a member": 'POST /book {"name": "Ben"}'},
        {"a member": "GET /booked"},
        {"a member": "GET /me"},
        {"a stranger": "GET /page"},
    ]
    record(small, small_plan(*visits, everyone={"X-App": "shop"}))

    first, booked, second, me, page = (
        visit["gets"] for visit in read_record(small)["visits"]
    )
    assert first["data"] == [{"name": "Ana"}]
    assert booked == {"status": 201, "data": None, "other": False}
    assert second["data"] == [{"name": "Ana"}, {"name": "Ben"}]
    assert me["data"] == {"name": "Ana", "mark": "shop"}
    assert page == {"status": 200, "data": None, "other": True}
    assert not check(small)


def test_what_is_new_each_time_isnt_a_change(small: Path) -> None:
    """The time of day is no reason to stop a repair."""
    record(small, small_plan({"a stranger": "GET /clock"}))

    (visit,) = read_record(small)["visits"]
    assert visit["gets"]["data"] == {"at": CHANGES, "zone": "UTC"}
    assert not check(small)
    reword(small, '"UTC"', '"CET"', "app.py")
    assert check(small) == [
        "a stranger: GET /clock has something else in it now, at zone."
    ]
    reword(small, '"at": time.time_ns(), ', "", "app.py")
    assert check(small) == [
        "a stranger: GET /clock has something else in it now, at at."
    ]


TOP = "has something else in it now, at the top."


@pytest.mark.parametrize(
    "path, before, after, problem",
    [
        ("/booked", '["Ana"]', '["Ana", "Ben"]', TOP),
        ("/booked", '["Ana"]', '["Ben"]', TOP.replace("the top", "row 1 name")),
        ("/one", "(200, 1)", "(200, True)", TOP),
        ("/one", "(200, 1)", "(200, None)", TOP),
        ("/one", "(200, 1)", "(202, 1)", "answered 202, and it used to answer 200."),
        (
            "/page",
            '(200, "<h1>',
            '(500, "<h1>',
            "answered 500, and it used to answer 200.",
        ),
        (
            "/page",
            '"<h1>Hello</h1>"',
            "1",
            "answered with another kind of thing than before.",
        ),
        ("/me", '"nowhere"', '"/me"', "gave no answer, and it used to answer 200."),
    ],
    ids=["more", "a word", "true", "none", "status", "broken", "kind", "gone"],
)
def test_each_change_is_named(
    small: Path, path: str, before: str, after: str, problem: str
) -> None:
    """The person hears what's different, and where."""
    record(small, small_plan({"a member": f"GET {path}"}))

    reword(small, before, after, "app.py")

    assert check(small) == [f"a member: GET {path} {problem}"]


def test_someone_who_is_let_in_with_nothing_to_see_gets_nothing(small: Path) -> None:
    """Some databases answer a stranger with an empty list and not with a no."""
    record(
        small,
        small_plan(
            records={"GET /mine": "a member"},
            accounts={"a member": {"X-Name": "Ana"}, "another member": {}},
        ),
    )

    assert [(v["who"], v["gets"]) for v in read_record(small)["visits"]] == [
        ("a stranger", "nothing"),
        ("a member", {"status": 200, "data": {"data": ["Ana"]}, "other": False}),
        ("another member", "nothing"),
    ]
    reword(small, '"/mine": (200', '"/mine": (503', "app.py")
    assert check(small)[0] == (
        "a stranger: GET /mine answered 503, and it used to say no."
    )


@pytest.mark.parametrize(
    "visit, problem",
    [
        ({"a member": "GET /broken"}, "a member: GET /broken doesn't work today"),
        ({"a member": "GET /nowhere"}, "a member: GET /nowhere doesn't work today"),
        ({"a member": "GET /kept"}, "a member: GET /kept came out differently"),
    ],
)
def test_what_doesnt_work_isnt_written_down(
    small: Path, visit: dict[str, str], problem: str
) -> None:
    """A test would hold the fault in place, or fail for no reason."""
    with pytest.raises(BehaviorError, match=problem):
        record(small, small_plan(visit))

    assert not (small / "tests").exists()


def test_a_visit_through_a_hole_is_refused(kiln: Path) -> None:
    """It would call the hole right."""
    with pytest.raises(
        BehaviorError, match="a stranger: GET /api/tables/messages is a hole"
    ):
        record(kiln, write_plan(visits=[{"a stranger": "GET /api/tables/messages"}]))


def test_a_door_that_stays_unclear_is_named(small: Path) -> None:
    """Leaving it out in silence would look like it was written down."""
    plan = small_plan({"a member": "GET /me"}, tables={"visits": "GET /broken"})

    found = record(small, plan)

    assert found.unsure == [
        "The visits table: As a stranger, the app answered 500. As a member, the app "
        "answered 500. As another member, there's no test account for another member."
    ]
    assert list_visits(small) == ["a member: GET /me"]


def test_a_plan_with_nothing_to_do_is_refused(small: Path) -> None:
    """An empty check always passes."""
    with pytest.raises(BehaviorError, match="There's nothing to write down"):
        record(small, small_plan())


@pytest.mark.parametrize(
    "start",
    [
        None,
        [],
        {"run": []},
        {"run": "npm start"},
        {"run": [1]},
        {"run": ["npm"], "settings": []},
        {"run": ["npm"], "settings": {"PORT": 8000}},
        {"run": ["npm"], "port": "8000"},
        {"run": ["npm"], "shell": True},
    ],
)
def test_a_start_that_makes_no_sense_is_refused(small: Path, start: Any) -> None:
    """The message shows how to write it."""
    with pytest.raises(PlanError, match="Say how to start the copy"):
        record(small, small_plan({"a member": "GET /me"}, start=start))


@pytest.mark.parametrize(
    "visits",
    [
        {"a member": "GET /me"},
        ["GET /me"],
        [{"a member": "GET /me", "an admin": "GET /me"}],
        [{"a helper": "GET /me"}],
        [{"another member": "GET /me"}],
    ],
)
def test_visits_that_make_no_sense_are_refused(small: Path, visits: Any) -> None:
    """Each one is somebody on the plan who asks for one thing."""
    with pytest.raises(PlanError, match="Each visit is one person and one request"):
        record(small, small_plan(visits=visits))


def test_a_copy_never_starts_with_the_apps_own_settings(kiln: Path) -> None:
    """It would change what real people have."""
    start = {"run": ["python3", SERVER], "settings": {"PORT": "{port}"}}
    (kiln / ".env.example").write_text("SHOP_NAME=\n", encoding="utf-8")

    with pytest.raises(BehaviorError) as stopped:
        record(kiln, write_plan(start=start))

    assert str(stopped.value).startswith(
        "DATABASE_URL, RESEND_API_KEY would reach the copy from .env."
    )


def test_a_setting_that_came_later_is_noticed(small: Path) -> None:
    """The settings file can grow between two checks."""
    plan = small_plan({"a member": "GET /me"})
    record(small, plan)
    (small / ".env").write_text("# mail\nMAIL_KEY=x\n", encoding="utf-8")

    with pytest.raises(BehaviorError, match="MAIL_KEY would reach the copy"):
        check(small)
    with pytest.raises(BehaviorError, match="MAIL_KEY would reach the copy"):
        record(small, plan)


def test_a_real_key_never_goes_into_the_tests(kiln: Path) -> None:
    """The settings of the plan end up in the repo."""
    (line,) = (
        line
        for line in (kiln / ".env").read_text(encoding="utf-8").splitlines()
        if line.startswith("RESEND_API_KEY=")
    )
    name, _, value = line.partition("=")
    plan = json.loads(write_plan())
    plan["start"]["settings"][name] = value

    with pytest.raises(BehaviorError, match="holds a key") as stopped:
        record(kiln, json.dumps(plan))

    assert value not in str(stopped.value)


def test_a_key_in_an_answer_stops_it_too(small: Path) -> None:
    """An app can hand its own key out."""
    # Put together here, so that no scanner takes this file for a leak.
    key = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc"
    reword(small, '"/one": (200, 1)', f'"/one": (200, "{key}")', "app.py")
    reword(small, '(200, "sk', '(200, ["sk', "app.py")
    reword(small, 'dc")', 'dc"])', "app.py")

    with pytest.raises(BehaviorError, match="holds a key"):
        record(small, small_plan({"a member": "GET /one"}))

    assert not (small / "tests").exists()


def test_nothing_is_written_over_a_broken_app(kiln: Path) -> None:
    """The fault would be taken for what the app does."""
    record(kiln, write_plan())
    before = read_record(kiln)
    reword(kiln, "select * from classes", "select id from classes")

    with pytest.raises(BehaviorError) as stopped:
        record(kiln, write_plan())

    assert str(stopped.value).splitlines() == [
        "The app does something else than before, so nothing was written:",
        *(f"- {change}" for change in check(kiln)),
    ]
    assert read_record(kiln) == before


def test_no_visit_gets_lost(small: Path) -> None:
    """A shorter plan would let a fault through."""
    me, page = {"a member": "GET /me"}, {"a stranger": "GET /page"}
    record(small, small_plan(me, page, me))

    with pytest.raises(BehaviorError, match="no longer be checked") as stopped:
        record(small, small_plan(me))

    assert str(stopped.value).splitlines()[1:] == [
        "- a member: GET /me",
        "- a stranger: GET /page",
    ]
    assert len(list_visits(small)) == 3


@pytest.mark.parametrize(
    "name, text",
    [
        ("behavior.json", "{}"),
        ("behavior.json", "not JSON"),
        ("behavior.json", '{"start": {"run": ["true"]}, "visits": [1]}'),
        ("behavior.json", '{"start": {"run": []}, "visits": []}'),
        ("check_behavior.py", "print('mine')"),
    ],
)
def test_a_file_of_the_apps_own_stays(small: Path, name: str, text: str) -> None:
    """Someone wrote it for a reason."""
    path = small / "tests" / "behavior" / name
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")

    with pytest.raises(BehaviorError, match=f"tests/behavior/{name} is there already"):
        record(small, small_plan({"a member": "GET /me"}))

    assert path.read_text(encoding="utf-8") == text


def test_nothing_is_written_outside_the_app(small: Path, tmp_path: Path) -> None:
    """A link in someone else's code can lead anywhere."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (small / "tests").symlink_to(outside)

    with pytest.raises(BehaviorError, match="tests/behavior is there already"):
        record(small, small_plan({"a member": "GET /me"}))

    assert not list(outside.iterdir())


@pytest.mark.parametrize("name", ["behavior.json", "check_behavior.py"])
def test_a_link_to_a_missing_file_is_refused(
    small: Path, tmp_path: Path, name: str
) -> None:
    """Writing to it would make that file, wherever it is."""
    folder = small / "tests" / "behavior"
    folder.mkdir(parents=True)
    (folder / name).symlink_to(tmp_path / "outside")

    with pytest.raises(BehaviorError, match=f"tests/behavior/{name} is there already"):
        record(small, small_plan({"a member": "GET /me"}))

    assert not (tmp_path / "outside").exists()
