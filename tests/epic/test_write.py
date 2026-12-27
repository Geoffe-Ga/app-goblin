"""The scoped plan becomes ordered issues that stand alone."""

import json
from pathlib import Path
from typing import Any

import pytest
import scope

from tests.epic.conftest import change, has_today, issue, planning, set_scope, write

PARTS = ("role", "goal", "context", "format", "examples", "limits")


def read(app: Path, name: str) -> str:
    """Return the page of one epic or issue."""
    return planning(app, f"epic/{name}.md").read_text(encoding="utf-8")


def test_the_skills_own_example_becomes_a_page_for_each(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The example is what people copy, so it has to pass."""
    assert write(app) == 0

    folder = planning(app, "epic")
    assert sorted(path.stem for path in folder.iterdir()) == [
        "E1",
        "E1.1",
        "E1.2",
        "E2",
        "E2.1",
    ]
    assert capsys.readouterr().out == (
        f"Wrote 3 issues in 2 epics, in {folder}. The scope guessed 11. "
        "The first one is E1.1.\n"
    )


def test_one_issue_is_counted_as_one(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A tiny plan reads like one."""
    set_scope(app, **{"staff-sign-in": "Skeletal"})
    change(app, lambda held: held["epics"].pop())
    change(app, lambda held: held["epics"][0]["issues"].pop())

    assert write(app) == 0
    assert capsys.readouterr().out.startswith("Wrote 1 issue in 1 epic, in ")


def test_an_issue_says_all_a_stranger_needs(app: Path) -> None:
    """Six parts, where it belongs, what was chosen and what was left out."""
    write(app)

    page = read(app, "E2.1")
    assert page.startswith(
        "# feat(sign-in): keep the list of visits behind a sign-in\n\n## Role\n\n"
        "You're a senior Python engineer who knows how sign-ins get broken.\n\n"
        "## Goal\n\nSomeone who isn't signed in gets no visits"
    )
    assert (
        "\n\n## Context\n\n"
        "- **Epic:** E2, Sign in as staff\n"
        "- **Must be merged first:** E1.1, E1.2\n"
        "- **Files it reads or changes:** `server/main.py`\n"
        "- **Files it makes:** `server/sign_in.py`, `tests/test_sign_in.py`\n"
        "- **The plan:** `docs/goblin/SPEC.md`, `docs/goblin/DECISIONS.md`\n\n"
        "`server/bookings.py` gives the list to anyone now."
    ) in page
    assert (
        "\n\n### What the plan says about Signing in for staff\n\n"
        "**In this version, Solid:**\n\n"
        "- One shared sign-in for the salon.\n"
        "- Each person signs in as themselves, and can reset a password.\n\n"
        "**Done means:**\n\n"
        "- Without signing in, nobody sees a booking.\n"
        "- Someone who left can't sign in anymore.\n\n"
        "**Not in this version, so don't build it:**\n\n"
        "- The owner sees everything, and a stylist only their own visits.\n"
        "- A second step at sign-in, and a list of who opened what.\n\n"
        "## Output format\n\n"
    ) in page
    assert "\n\n## Examples\n\n`GET /bookings` without a sign-in answers 401" in page
    assert (
        "\n\n## Limits\n\n"
        "- One made-up member of staff. Adding real people comes next.\n"
        "- No password or key in the code.\n\n"
        "- This one opens its epic, and the others in it build on it. Keep it to the "
        "smallest part that really works.\n"
        "- `./scripts/check-all.sh` passes, and so does CI on the exact commit that "
        "merges.\n"
        "- Build only the part named in the goal. "
    ) in page


def test_a_feature_at_its_biggest_leaves_nothing_out(app: Path) -> None:
    """An empty list of cuts would only raise a question."""
    set_scope(app, booking="Bloated")
    write(app)

    assert "Not in this version" not in read(app, "E1.1")


def test_the_first_issue_waits_for_nothing_and_opens_the_epic(app: Path) -> None:
    """Every later issue of the epic waits for the skeleton."""
    write(app)

    first, second = read(app, "E1.1"), read(app, "E1.2")
    assert (
        "- **Must be merged first:** nothing, because this one comes first\n" in first
    )
    assert "- This is the skeleton of the whole app: the thinnest path " in first
    assert "- **Must be merged first:** E1.1\n" in second
    assert "skeleton" not in second
    assert "This one opens its epic" not in second
    assert "**Files it makes:**" not in second


def test_an_epic_says_when_its_done(app: Path) -> None:
    """The outcome is the thing to check."""
    write(app)

    assert read(app, "E1").startswith(
        "# Book a visit\n\n"
        "A customer books a free time from a phone, and the salon sees it.\n\n"
        "## Done means\n\n"
        "- [ ] Every issue in this epic is closed\n"
        "- [ ] A customer books a free time from a phone, and the salon sees it.\n"
    )


def test_no_check_script_is_named_when_the_repo_has_none(app: Path) -> None:
    """An issue can't name a script that isn't there, and neither can we."""
    (app / "scripts/check-all.sh").unlink()

    assert write(app) == 0
    assert "check-all" not in read(app, "E1.1")


def test_a_second_run_changes_nothing_and_drops_what_left_the_plan(app: Path) -> None:
    """A page without an issue would look like work to do."""
    write(app)
    first = {path: path.read_bytes() for path in planning(app, "epic").iterdir()}
    assert write(app) == 0
    assert {path: path.read_bytes() for path in first} == first

    change(app, lambda held: held["epics"][0]["issues"].pop(1))
    change(app, lambda held: issue(held, "E2.1").update(after=[]))
    assert write(app) == 0
    assert not planning(app, "epic/E1.2.md").exists()


def test_a_page_changed_by_hand_is_kept(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Someone's words are never replaced without a question."""
    write(app)
    page = planning(app, "epic/E1.2.md")
    page.write_text("Only on weekdays, please.", encoding="utf-8")
    other = read(app, "E1.1")
    change(app, lambda held: issue(held, "E1.1").update(goal="Something else."))

    assert write(app) == 1
    assert "changed by hand" in capsys.readouterr().err
    assert page.read_text(encoding="utf-8") == "Only on weekdays, please."
    assert read(app, "E1.1") == other


@pytest.mark.parametrize("part", PARTS)
def test_an_issue_without_one_of_the_six_parts_fails(
    app: Path, capsys: pytest.CaptureFixture[str], part: str
) -> None:
    """The message names the issue and the part."""
    change(app, lambda held: issue(held, "E1.2").pop(part))
    assert write(app) == 1
    assert f'- E1.2 needs words in "{part}".' in capsys.readouterr().err

    change(app, lambda held: issue(held, "E1.2").update({part: " "}))
    assert write(app) == 1
    assert f'- E1.2 needs words in "{part}".' in capsys.readouterr().err
    assert not planning(app, "epic").exists()


@pytest.mark.parametrize(
    "changes, name",
    [
        ({"files": ["server/calender.py"]}, "server/calender.py"),
        ({"files": ["../other-app/main.py"]}, "../other-app/main.py"),
        ({"goal": "Change `server/calender.py`."}, "server/calender.py"),
        ({"goal": "Fix `server/calender.py:12`."}, "server/calender.py"),
        (
            {"format": "`./scripts/check-most.sh --all` passes."},
            "scripts/check-most.sh",
        ),
        ({"limits": "Run `scripts/check`."}, "scripts/check"),
        ({"context": "See `./Makefile`."}, "Makefile"),
        ({"files": ["server/sign_in.py"]}, "server/sign_in.py"),
        ({"examples": "`pytest tests/test_x.py::test_y`"}, "tests/test_x.py"),
        ({"format": "```bash\n./scripts/check-most.sh\n```"}, "scripts/check-most.sh"),
        ({"format": "Run:\n\n```\n$ pytest tests/test_x.py\n```"}, "tests/test_x.py"),
        ({"format": "- So:\n  ~~~sh\n  cat a/b.txt\n  ~~~"}, "a/b.txt"),
        ({"format": "```\n./scripts/check-most.sh"}, "scripts/check-most.sh"),
        ({"format": "```ls```\n\nRun `./scripts/most.sh`."}, "scripts/most.sh"),
    ],
)
def test_an_issue_that_names_a_file_nobody_has_fails(
    app: Path, capsys: pytest.CaptureFixture[str], changes: Any, name: str
) -> None:
    """The last one is made by an issue that comes later."""
    change(app, lambda held: issue(held, "E1.2").update(changes))

    assert write(app) == 1
    assert (
        f"- E1.2 names {name}, which isn't in the repo, and no issue that it waits for "
        "makes it."
    ) in capsys.readouterr().err


def test_a_command_can_write_a_file_that_the_issue_makes(app: Path) -> None:
    """Nobody can tell from a command's words whether it reads or writes."""
    copy = "```bash\ncp server/main.py server/copy.py\n```"
    change(app, lambda held: issue(held, "E1.2").update(format=copy))
    assert write(app) == 1

    change(app, lambda held: issue(held, "E1.2").update(makes=["server/copy.py"]))
    assert write(app) == 0


def test_a_file_from_an_issue_it_doesnt_wait_for_fails(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """That issue could be stuck, and then the file would never come."""
    change(app, lambda held: issue(held, "E1.2").update(makes=["server/hours.py"]))
    change(app, lambda held: issue(held, "E2.1").update(files=["server/hours.py"]))
    assert write(app) == 0

    change(app, lambda held: issue(held, "E2.1").update(after=[]))
    assert write(app) == 1
    assert "E2.1 names server/hours.py" in capsys.readouterr().err


@pytest.mark.parametrize(
    "words",
    [
        "Answer `GET /bookings/list.json` at `https://example.com/a/b.html`.",
        "Send it as `text/html`, and/or as `application/json`.",
        "Use `server/main.py`, `./server/`, `server/bookings.py` and `page/`.",
        "Call `datetime.now` once, in `Python/3.12`.",
        "No code here: server/calender.py is only a word.",
        "```ts\nimport { free } from ./booking.ts\n```\n\nThen `server/main.py`.",
        "```bash\n# See server/calender.py\npython server/main.py\n```",
    ],
)
def test_other_code_isnt_taken_for_a_file(app: Path, words: str) -> None:
    """An address, a type or a function has nothing to look up."""
    change(app, lambda held: issue(held, "E1.2").update(context=words))

    assert write(app) == 0


@pytest.mark.parametrize("name", ["../server/x.py", "/etc/x", "./"])
def test_a_new_file_belongs_in_the_repo(
    app: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """Nobody can make a file outside it in a pull request."""
    change(app, lambda held: issue(held, "E1.2").update(makes=[name]))

    assert write(app) == 1
    assert f"E1.2 makes {name}, which isn't a place" in capsys.readouterr().err


def test_every_issue_traces_to_the_scope_and_every_feature_has_one(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing outside the chosen sizes gets in, and nothing chosen is lost."""
    change(app, lambda held: issue(held, "E2.1").update(builds=["reminders"]))
    assert write(app) == 1
    problems = capsys.readouterr().err
    assert (
        "- E2.1 builds reminders, and the scope has no such feature. "
        "It has: booking, staff-sign-in.\n"
    ) in problems
    assert "- No issue builds Signing in for staff (`staff-sign-in`).\n" in problems


def test_a_feature_on_hold_gets_no_issue_before_their_word(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They said not to start on it, so it isn't filed, and isn't missing either."""
    named = ["--folder", str(app), "--feature", "staff-sign-in"]
    assert scope.main(["hold", *named, "--until", "Until you say so."]) == 0
    assert write(app) == 1
    assert (
        "- E2.1 builds Signing in for staff, which is on hold: Until you say so. Leave "
        "the issue out until they say so. Then run scope.py go first.\n"
    ) in capsys.readouterr().err

    change(app, lambda held: held["epics"].pop())
    assert write(app) == 0

    assert scope.main(["go", *named]) == 0
    assert write(app) == 1
    assert "No issue builds Signing in for staff" in capsys.readouterr().err


def test_a_feature_that_was_cut_gets_no_issue(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """At Skeletal there's no sign-in at all, so none is missing either."""
    set_scope(app, **{"staff-sign-in": "Skeletal"})
    assert write(app) == 1
    assert (
        "- E2.1 builds Signing in for staff, which isn't in this version.\n"
    ) in capsys.readouterr().err

    change(app, lambda held: held["epics"].pop())
    assert write(app) == 0


def test_an_issue_waits_only_for_earlier_ones(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otherwise two issues could wait for each other."""
    change(app, lambda held: issue(held, "E1.2").update(after=["E2.1", "E9.9"]))

    assert write(app) == 1
    problems = capsys.readouterr().err
    assert "- E1.2 waits for E2.1, which doesn't come before it.\n" in problems
    assert "- E1.2 waits for E9.9, which doesn't come before it.\n" in problems


@pytest.mark.parametrize(
    "how, problem",
    [
        (lambda held: held.update(epics=[]), "The file needs a list of epics."),
        (lambda held: held.pop("epics"), "The file needs a list of epics."),
        (lambda held: held.update(extra=1), 'The file has a part called "extra"'),
        (lambda held: held["epics"][1].pop("id"), "Epic 2 needs an ID like E1."),
        (lambda held: held["epics"][1].update(id="E01"), "E01 needs an ID like E1."),
        (lambda held: held["epics"][0].pop("outcome"), 'E1 needs words in "outcome".'),
        (lambda held: held["epics"][0].update(title="x" * 101), "E1 needs a title of"),
        (lambda held: held["epics"][0].update(outcome="<!-- x"), "E1 has a hidden"),
        (lambda held: held["epics"][0].update(issues=[]), "E1 needs a list of issues."),
        (lambda held: held["epics"][0].update(issues=[1]), "E1, issue 1 has to be an"),
        (
            lambda held: held["epics"][1].update(id="E1"),
            "E1 is the ID of more than one.",
        ),
        (lambda held: issue(held, "E1.2").update(id="E1.1"), "E1.1 is the ID of more"),
        (lambda held: issue(held, "E1.2").update(id="E2.2"), "like E1.2 in E1."),
        (lambda held: issue(held, "E1.2").pop("builds"), 'E1.2 needs "builds"'),
        (lambda held: issue(held, "E1.2").update(after="E1.1"), '"after" to be a list'),
        (lambda held: issue(held, "E1.2").update(title="x" * 101), "100 characters"),
        (
            lambda held: issue(held, "E1.2").update(goal="A <!-- goblin:E9.9 -->"),
            "E1.2 has a hidden comment.",
        ),
    ],
)
def test_data_with_the_wrong_shape_fails(
    app: Path, capsys: pytest.CaptureFixture[str], how: Any, problem: str
) -> None:
    """Each message says which part it's about."""
    change(app, how)

    assert write(app) == 1
    assert problem in capsys.readouterr().err
    assert not planning(app, "epic").exists()


def test_every_problem_is_listed_at_once(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fixing one at a time would take a run for each."""
    change(app, lambda held: issue(held, "E1.1").pop("role"))
    change(app, lambda held: issue(held, "E2.1").pop("limits"))

    write(app)
    problems = capsys.readouterr().err
    assert problems.startswith(f"Fix this in {planning(app, 'epic.json')} first:\n- ")
    assert problems.count("\n- ") == 2


def test_it_needs_a_repo_a_scope_and_the_data(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each message says what comes first."""
    planning(app, "epic.json").write_text("{", encoding="utf-8")
    assert write(app) == 1
    assert "epic.json can't be read" in capsys.readouterr().err

    planning(app, "epic.json").unlink()
    assert write(app) == 1
    assert "Write the epic's data first." in capsys.readouterr().err

    planning(app, "scope.json").unlink()
    assert write(app) == 1
    assert "Nobody chose the sizes yet." in capsys.readouterr().err

    (app / ".git").rmdir()
    assert write(app) == 1
    assert "isn't a clone of a repo. Set up the repo first" in capsys.readouterr().err


def test_the_data_stays_as_it_was(app: Path) -> None:
    """The script only reads it."""
    before = json.loads(planning(app, "epic.json").read_text(encoding="utf-8"))
    write(app)

    assert json.loads(planning(app, "epic.json").read_text(encoding="utf-8")) == before


def test_what_a_half_built_app_has_needs_no_issue(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """At a bigger size than today's, something is missing again."""
    has_today(app, "Solid")
    change(app, lambda held: held["epics"].pop())
    assert write(app) == 0

    set_scope(app, **{"staff-sign-in": "Thorough"})
    capsys.readouterr()
    assert write(app) == 1
    assert (
        "- No issue builds Signing in for staff (`staff-sign-in`).\n"
        in capsys.readouterr().err
    )


def test_an_issue_says_what_the_app_does_today(app: Path) -> None:
    """A thread would build it a second time otherwise."""
    has_today(app, "Lean")
    write(app)

    assert (
        "**In this version, Solid:**\n\n"
        "- One shared sign-in for the salon. *(in the app today)*\n"
        "- Each person signs in as themselves, and can reset a password.\n"
    ) in read(app, "E2.1")
    assert "skeleton" not in read(app, "E1.1")
    assert "- This one opens its epic" in read(app, "E1.1")


def test_what_has_to_leave_the_app_needs_an_issue(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Somebody may use it, so it never just stays behind."""
    has_today(app, "Solid")
    set_scope(app, **{"staff-sign-in": "Skeletal"})
    assert write(app) == 0
    assert (
        "**In the app today, and it has to go:**\n\n"
        "- One shared sign-in for the salon.\n"
        "- Each person signs in as themselves, and can reset a password.\n\n"
        "**Not in this version, so don't build it:**\n\n"
        "- The owner sees everything"
    ) in read(app, "E2.1")

    change(app, lambda held: held["epics"].pop())
    capsys.readouterr()
    assert write(app) == 1
    assert "- No issue takes out Signing in for staff" in capsys.readouterr().err
