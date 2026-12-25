"""Work waits for a choice the person hasn't made, and only for that one."""

import json
from pathlib import Path

import decisions
import pytest
from goblin.decide.agreed import NOT_NAMED

from tests.decide.salon import NOTE, SHEET, apply, block, page_of, saved

PAYMENTS = (
    "- Payments (2026-12-25-salon/payments): going with At the desk for now. "
    "Settle it before the first issue that takes money. "
    "Options: At the desk (none); Card online (card). "
    "Sheet: docs/goblin/decisions/2026-12-25-salon.json\n"
)


@pytest.fixture(name="answered")
def make_answered(app: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """Make an app where everything but the payments is settled."""
    assert apply(app, block()) == 0
    capsys.readouterr()
    return app


def ready(app: Path, issue: str) -> int:
    """Ask whether work on an issue can start."""
    path = app.parent / "issue.md"
    path.write_text(issue, encoding="utf-8")
    return decisions.main(["ready", "--folder", str(app), "--issue", str(path)])


def settle(app: Path, *options: str) -> int:
    """Save an answer from the chat."""
    return decisions.main(["settle", "--folder", str(app), *options])


@pytest.mark.parametrize(
    "line",
    [
        "Needs decisions: payments",
        "needs decision: Payments",
        "- **Needs decisions:** `database`, `2026-12-25-salon/payments`",
        "Needs decisions: database\r\nNeeds decisions: payments\r\n",
        "Needs decisions: none, payments",
    ],
)
def test_work_that_needs_an_open_choice_stops(
    answered: Path, capsys: pytest.CaptureFixture[str], line: str
) -> None:
    """The person is asked first, with the options at hand."""
    assert ready(answered, f"## Take a deposit\n\n{line}\n") == 1
    assert capsys.readouterr().err == (
        "Ask the person before you start. This work depends on a choice they haven't "
        f"made:\n{PAYMENTS}"
        "Show them the case for each option, from the sheet. Then save what they say "
        "in chat with decisions.py settle.\n"
    )


@pytest.mark.parametrize("names", ["database", "none", "`database`, reminders"])
def test_other_work_goes_on(
    answered: Path, capsys: pytest.CaptureFixture[str], names: str
) -> None:
    """An open choice holds up only what depends on it, and still shows."""
    assert ready(answered, f"Needs decisions: {names}") == 0
    assert capsys.readouterr().out == (
        "It can start. By its own words it doesn't depend on these, which aren't "
        f"settled:\n{PAYMENTS}"
    )


def test_an_issue_that_names_nothing_stops(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody has looked yet at whether it depends on the open choice."""
    assert ready(answered, "Take a deposit. It needs decisions, I think.") == 1
    problem = capsys.readouterr().err
    assert PAYMENTS in problem
    assert '"Needs decisions: payments" or "Needs decisions: none"' in problem


def test_a_name_that_no_sheet_has_stops(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A slip in the name can't let the work through."""
    assert ready(answered, "Needs decisions: payment, database") == 1
    assert capsys.readouterr().err == "No sheet asks about payment.\n"


def test_a_sheet_nobody_answered_holds_everything_it_asks(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No answer isn't a yes to the goblin's pick."""
    assert ready(app, "Needs decisions: database") == 1
    problem = capsys.readouterr().err
    assert "Where bookings live (2026-12-25-salon/database): they gave no" in problem
    assert "Settle it before any work that depends on it." in problem


def test_a_decision_called_none_still_stops_its_work(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The word for "no decision" can't wave it through."""
    path = app / "docs/goblin/decisions/2026-12-25-salon.json"
    source = path.read_text(encoding="utf-8")
    path.write_text(source.replace('"id": "payments"', '"id": "none"'), "utf-8")
    assert ready(app, "Needs decisions: none") == 1
    assert "- Payments (2026-12-25-salon/none)" in capsys.readouterr().err


def test_an_app_with_no_sheet_is_free_to_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Not every app needs a sheet."""
    assert ready(tmp_path / "app", "Anything") == 0
    assert capsys.readouterr().out == "It can start. Every decision is settled.\n"


def test_an_answer_in_chat_settles_it(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Once they've chosen, the work starts and the page says so."""
    options = ["--decision", "payments", "--choice", "card", "--note", "From May"]
    assert settle(answered, *options) == 0
    assert capsys.readouterr().out == (f"Settled. Payments: Card online\n{NOT_NAMED}\n")
    page = page_of(answered).read_text(encoding="utf-8")
    assert "**Card online** (`payments`)\n\n> From May\n" in page
    assert "Not settled" not in page
    assert saved(answered)["answers"][2] == {
        "id": "payments",
        "status": "decided",
        "choice": ["card"],
        "other": "",
        "notes": "From May",
    }
    assert ready(answered, "Needs decisions: payments") == 0


def test_settling_again_keeps_the_notes(answered: Path) -> None:
    """A change of mind adds to what they said before."""
    options = ["--decision", "database", "--other", "A paper book", "--note", "Really"]
    assert settle(answered, *options) == 0
    database = saved(answered)["answers"][0]
    assert database["choice"] == ["__other"]
    assert database["other"] == "A paper book"
    assert database["notes"] == f"{NOTE}\n\nReally"


def test_a_question_can_take_several_answers(answered: Path) -> None:
    """Pick-any questions take each choice they name."""
    options = ["--decision", "reminders", "--choice", "email", "--choice", "text"]
    assert settle(answered, *options) == 0
    assert saved(answered)["answers"][1]["choice"] == ["email", "text"]


@pytest.mark.parametrize(
    ("options", "words"),
    [
        (["--decision", "colour", "--choice", "red"], "No sheet asks about colour."),
        (["--decision", "payments"], "Choose from none, card, or use --other."),
        (["--decision", "payments", "--choice", "cash"], "Choose from none, card"),
        (
            ["--decision", "payments", "--choice", "card", "--other", "Both"],
            "Payments takes one choice.",
        ),
    ],
)
def test_an_answer_that_fits_nothing_is_refused(
    answered: Path, capsys: pytest.CaptureFixture[str], options: list[str], words: str
) -> None:
    """Nothing changes until the answer is one the sheet can hold."""
    before = page_of(answered).read_bytes(), saved(answered)
    assert settle(answered, *options) == 1
    assert words in capsys.readouterr().err
    assert (page_of(answered).read_bytes(), saved(answered)) == before


def test_two_sheets_can_ask_under_one_name(
    answered: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The short name then means both for an issue, and is too short to settle."""
    path = answered / "docs/goblin/decisions/later-calls.json"
    path.write_text(json.dumps(SHEET | {"id": "later-calls"}), encoding="utf-8")
    assert ready(answered, "Needs decisions: database") == 1
    capsys.readouterr()

    assert settle(answered, "--decision", "database", "--choice", "sqlite") == 1
    assert capsys.readouterr().err == (
        "Say which one: 2026-12-25-salon/database, later-calls/database.\n"
    )
    name = "later-calls/database"
    assert settle(answered, "--decision", name, "--choice", "sqlite") == 0
    assert saved(answered)["answers"][0]["choice"] == ["postgres"]
    assert ready(answered, "Needs decisions: database") == 0
