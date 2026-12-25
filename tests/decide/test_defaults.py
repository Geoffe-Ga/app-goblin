"""The choices the goblin made by itself are in one list, and easy to change."""

import json
from itertools import chain
from pathlib import Path
from typing import Any

import decisions
import pytest
from goblin.decide.agreed import NOT_NAMED

from tests.decide.salon import apply, block, page_of, saved
from tests.spec.conftest import read_example

DATABASE = "2026-12-25-salon/database"
HOSTING = {
    "--id": "hosting",
    "--title": "Where it runs",
    "--choice": "Railway",
    "--reason": "It runs the app and its database in one place.",
    "--change": "Say where. It takes a day before launch and longer after it.",
}


WHOLE = {name.removeprefix("--"): value for name, value in HOSTING.items()} | {
    "matters_for": ["F03"],
    "ask_again": {},
}


@pytest.fixture(name="answered")
def make_answered(app: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """Make an app where everything but the payments is settled."""
    assert apply(app, block()) == 0
    capsys.readouterr()
    return app


def run(app: Path, command: str, *options: str) -> int:
    """Run one command on the app."""
    return decisions.main([command, "--folder", str(app), *options])


def add(app: Path, *more: str, **changed: str) -> int:
    """List where the app runs, with some of the options changed."""
    options = HOSTING | {f"--{name}": value for name, value in changed.items()}
    return run(app, "add-default", *chain.from_iterable(options.items()), *more)


def change(app: Path, choice: str) -> int:
    """Run the app somewhere else."""
    options = ["--id", "hosting", "--choice", choice, "--reason", "They asked."]
    return run(app, "change-default", *options)


def ready(app: Path, names: str) -> int:
    """Ask whether work that needs these decisions can start."""
    path = app.parent / "issue.md"
    path.write_text(f"Needs decisions: {names}", encoding="utf-8")
    return run(app, "ready", "--issue", str(path))


def kept(app: Path) -> Any:
    """Return the saved list."""
    path = app / "docs/goblin/defaults.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_choice_is_listed_with_its_reason_and_a_way_to_change_it(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """People find it in DECISIONS.md, after what they chose themselves."""
    before = page_of(answered).read_text(encoding="utf-8")
    matters = ["--matters-for", "database", "--matters-for", "F03"]
    assert add(answered, *matters) == 0
    assert add(answered, id="language", title="Language", choice="Python\n -->") == 0
    assert capsys.readouterr().out == (
        "Listed. Where it runs: Railway\nListed. Language: Python -->\n"
    )
    page = page_of(answered).read_text(encoding="utf-8")
    assert page.startswith(before)
    assert (
        "### Where it runs\n\n"
        "**Railway** (`hosting`)\n\n"
        "- **Why:** It runs the app and its database in one place.\n"
        "- **To change it:** Say where. It takes a day before launch and longer "
        "after it.\n"
        "- **Matters for:** Where bookings live, F03\n\n"
        "### Language\n\n**Python -->** (`language`)\n"
    ) in page
    assert "Ask again about" not in page
    assert [each["id"] for each in kept(answered)] == ["hosting", "language"]
    assert kept(answered)[0]["matters_for"] == [DATABASE, "F03"]


@pytest.mark.parametrize(
    ("more", "changed", "words"),
    [
        ([], {"reason": " "}, "It has no reason."),
        ([], {"change": ""}, "It has no change."),
        ([], {"id": "Hosting"}, "Use small letters, digits and hyphens"),
        ([], {"id": "database"}, "A sheet already asks about database."),
        (
            ["--matters-for", "colour"],
            {},
            "No sheet asks about colour, and the spec has",
        ),
    ],
)
def test_a_choice_that_isnt_whole_is_refused(
    answered: Path,
    capsys: pytest.CaptureFixture[str],
    more: list[str],
    changed: dict[str, str],
    words: str,
) -> None:
    """Every line in the list has a reason and a way to change it."""
    before = page_of(answered).read_bytes()
    assert add(answered, *more, **changed) == 1
    assert words in capsys.readouterr().err
    assert page_of(answered).read_bytes() == before
    assert not (answered / "docs/goblin/defaults.json").exists()


def test_a_choice_is_listed_once(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A second one under the same name could hide the first."""
    assert add(app) == 0
    assert add(app, choice="Fly") == 1
    assert "hosting is listed. Use change-default" in capsys.readouterr().err
    assert kept(app)[0]["choice"] == "Railway"


def test_a_change_asks_again_only_what_rests_on_it(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The database was chosen for Railway. The reminders weren't."""
    matters = ["--matters-for", "database", "--matters-for", "payments"]
    add(answered, *matters, "--matters-for", "F03")
    capsys.readouterr()
    assert change(answered, "Fly") == 0
    assert capsys.readouterr().out == (
        "Changed. Where it runs: Fly. It was Railway.\n"
        "Ask about these again before work that depends on them:\n"
        f"- Where bookings live ({DATABASE}): they chose Postgres when it was "
        "Railway.\n"
        "Read these parts of the spec again: F03.\n"
    )
    page = page_of(answered).read_text(encoding="utf-8")
    assert "**Fly** (`hosting`)\n\n- **Why:** They asked.\n" in page
    assert "- **Ask again about:** Where bookings live\n" in page

    assert ready(answered, "reminders, hosting") == 0
    capsys.readouterr()
    assert ready(answered, "database") == 1
    assert (
        f"- Where bookings live ({DATABASE}): they chose Postgres, but Where it runs "
        "was Railway then, and is Fly now."
    ) in capsys.readouterr().err


def test_the_same_answer_again_settles_it(answered: Path) -> None:
    """They may well keep what they had. Then nobody asks a third time."""
    add(answered, "--matters-for", "database")
    change(answered, "Fly")
    options = ["--decision", "database", "--choice", "postgres"]
    assert run(answered, "settle", *options) == 0
    assert "Ask again about" not in page_of(answered).read_text(encoding="utf-8")
    assert kept(answered)[0]["ask_again"] == {}
    assert ready(answered, "database") == 0


def test_another_answer_on_the_sheet_settles_it_too(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A pasted block counts where it says something new, and says where not."""
    add(answered, "--matters-for", "database")
    change(answered, "Fly")
    capsys.readouterr()
    assert apply(answered, block()) == 0
    assert capsys.readouterr().out.endswith(
        "The same answer as before doesn't show that they know what changed since. "
        "Ask them, and save what they say with settle:\n"
        "- Where bookings live: Where it runs was Railway then, and is Fly now\n"
        f"{NOT_NAMED}\n"
    )
    assert ready(answered, "database") == 1
    capsys.readouterr()

    text = block().replace('"postgres"', '"sqlite"')
    assert apply(answered, text.replace("): Postgres", "): SQLite file")) == 0
    assert "doesn't show" not in capsys.readouterr().out
    assert saved(answered)["answers"][0]["choice"] == ["sqlite"]
    assert ready(answered, "database") == 0


def test_changing_back_asks_nothing(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The decision was made under that very choice."""
    add(answered, "--matters-for", "database")
    change(answered, "Fly")
    change(answered, "Render")
    assert kept(answered)[0]["ask_again"] == {DATABASE: "Railway"}
    capsys.readouterr()
    assert change(answered, "Railway") == 0
    assert capsys.readouterr().out == (
        "Changed. Where it runs: Railway. It was Render.\n"
        "Nothing has to be asked again.\n"
    )
    assert ready(answered, "database") == 0


def test_only_a_listed_choice_can_change(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A slip in the name doesn't start a new entry."""
    assert change(app, "Fly") == 1
    assert "no choice called hosting" in capsys.readouterr().err


def test_every_choice_the_spec_rests_on_is_listed(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The spec can't hide one."""
    assert run(app, "defaults") == 0
    assert capsys.readouterr().out == "The goblin made no choice by itself yet.\n"
    spec = app / "docs/goblin/SPEC.md"
    spec.write_text(
        "Runs on Railway (default: `hosting`), in Python (default: `language`).\n",
        encoding="utf-8",
    )
    add(app)
    capsys.readouterr()
    assert run(app, "defaults") == 1
    assert capsys.readouterr().err == (
        "SPEC.md rests on choices that aren't listed: language. Add each one with "
        "add-default.\n"
    )
    add(app, id="language", title="Language", choice="Python")
    capsys.readouterr()
    assert run(app, "defaults") == 0
    assert capsys.readouterr().out == (
        "- Where it runs (hosting): Railway\n- Language (language): Python\n"
    )


@pytest.mark.parametrize(
    "broken",
    [
        "{",
        "[3]",
        '[{"id": "x"}]',
        json.dumps([WHOLE | {"ask_again": []}]),
        json.dumps([WHOLE | {"ask_again": {"database": 3}}]),
        json.dumps([WHOLE | {"matters_for": [3]}]),
        json.dumps([WHOLE | {"matters_for": "database"}]),
        json.dumps([WHOLE | {"more": "words"}]),
        json.dumps([WHOLE | {"reason": None}]),
    ],
)
def test_a_broken_list_stops_everything(
    app: Path, capsys: pytest.CaptureFixture[str], broken: str
) -> None:
    """Guessing could lose a choice."""
    (app / "docs/goblin/defaults.json").write_text(broken, encoding="utf-8")
    assert ready(app, "database") == 1
    assert "defaults.json can't be read" in capsys.readouterr().err
    assert run(app, "defaults") == 1


def test_a_list_changed_by_hand_is_left_alone(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Someone may have written their answer right into the page."""
    add(app)
    page = page_of(app)
    text = page.read_text(encoding="utf-8").replace("**Railway**", "**Fly, please**")
    page.write_text(text, encoding="utf-8")
    assert change(app, "Render") == 1
    assert "about defaults was changed by hand" in capsys.readouterr().err
    assert page.read_text(encoding="utf-8") == text
    assert kept(app)[0]["choice"] == "Railway"


def write_spec(app: Path, **changed: object) -> None:
    """Save the example spec, with some of its first feature changed."""
    held = read_example()
    held["features"][0] |= changed
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")


@pytest.mark.parametrize("name", ["booking", "spec/booking"])
def test_a_choice_can_matter_for_a_feature_in_the_spec(
    answered: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """Changing it says which part of the spec to read again."""
    write_spec(answered)
    assert add(answered, "--matters-for", name) == 0
    assert kept(answered)[0]["matters_for"] == ["spec/booking"]
    page = page_of(answered).read_text(encoding="utf-8")
    assert "- **Matters for:** booking\n" in page
    capsys.readouterr()

    assert change(answered, "Fly") == 0
    assert capsys.readouterr().out.endswith(
        "\nRead these parts of the spec again: booking.\n"
    )


def test_a_name_that_a_decision_and_a_feature_share_is_refused(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Either one could be meant, and each has a longer name."""
    write_spec(answered, id="database")

    assert add(answered, "--matters-for", "database") == 1
    said = f"Say which one: {DATABASE}, spec/database.\n"
    assert capsys.readouterr().err == said

    matters = ["--matters-for", DATABASE, "--matters-for", "spec/database"]
    assert add(answered, *matters) == 0
    assert kept(answered)[0]["matters_for"] == [DATABASE, "spec/database"]


@pytest.mark.parametrize("name", ["colour", "spec/colour"])
def test_a_feature_that_the_spec_does_not_have_is_refused(
    answered: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """Nobody could read that part again."""
    write_spec(answered)

    assert add(answered, "--matters-for", name) == 1
    assert "and the spec has no feature with that ID." in capsys.readouterr().err
    assert not (answered / "docs/goblin/defaults.json").exists()


def test_a_spec_that_is_not_whole_is_explained(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person reads what to fix, never a traceback."""
    write_spec(answered, origin="wished")

    assert add(answered, "--matters-for", "booking") == 1
    assert 'Booking a visit needs an "origin"' in capsys.readouterr().err
