"""The answers on a sheet are the yes to the decisions, and to nothing unseen."""

import json
from pathlib import Path

import decisions
import pytest
from goblin.decide.agreed import MORE_THERE, NOTHING_PICKED, ON_RECORD

from tests.approvals.apps import IN_CHAT, MESSAGE
from tests.approvals.apps import run as approve
from tests.approvals.apps import saved as state_of
from tests.decide.salon import ANSWERS, SHEET, block, page_of
from tests.decide.test_defaults import add, change

LATER = ("--message", "msg_02", "--from", "chat")


def paste(app: Path, text: str, *message: str) -> int:
    """Save a block from the person's own message."""
    pasted = app.parent / "pasted.md"
    pasted.write_text(text, encoding="utf-8")
    named = message or IN_CHAT
    return decisions.main(
        ["apply", "--folder", str(app), "--block", str(pasted), *named]
    )


def say(app: Path, decision: str, choice: str, *message: str) -> int:
    """Save one answer from the person's own message."""
    options = ["--decision", decision, "--choice", choice, *message]
    return decisions.main(["settle", "--folder", str(app), *options])


def check(app: Path, message: str = MESSAGE) -> int:
    """Ask whether this message is the yes to the decisions."""
    return approve(app, "check", "decisions", "--message", message)


def last_line(capsys: pytest.CaptureFixture[str]) -> str:
    """Return what the script said about the yes."""
    return capsys.readouterr().out.splitlines()[-1]


def test_one_answered_sheet_is_the_yes(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody has to agree to their own picks."""
    assert paste(app, block()) == 0

    assert last_line(capsys) == ON_RECORD
    assert check(app) == 0
    assert check(app, "msg_02") == 1


def test_an_answer_in_the_chat_moves_the_yes_along(app: Path) -> None:
    """The newest message is the one that fits the page."""
    paste(app, block())

    assert say(app, "payments", "card", *LATER) == 0

    assert check(app) == 1
    assert check(app, "msg_02") == 0


def test_a_sheet_answered_in_the_chat_needs_no_block(app: Path) -> None:
    """Each answer adds to a page that they made themselves."""
    for each in SHEET["decisions"]:
        assert say(app, each["id"], each["options"][0]["id"], *IN_CHAT) == 0

    assert check(app) == 0


def test_the_same_sheet_again_needs_no_second_look(app: Path) -> None:
    """Its old answers are about to be replaced by theirs."""
    paste(app, block())
    page_of(app).parent.joinpath("state.json").unlink()

    assert paste(app, block(), *LATER) == 0

    assert check(app, "msg_02") == 0


@pytest.mark.parametrize("shown", [True, False])
def test_the_goblins_own_choices_have_to_be_shown(
    app: Path, capsys: pytest.CaptureFixture[str], *, shown: bool
) -> None:
    """A yes can't cover a list that they never saw."""
    add(app)
    if shown:
        assert approve(app, "ask", "decisions") == 0
    assert paste(app, block()) == 0

    assert last_line(capsys) == (ON_RECORD if shown else MORE_THERE)
    assert (check(app) == 0) == shown


def test_a_choice_that_changed_since_is_not_covered(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They said yes to a page that's gone."""
    add(app, "--matters-for", "database")
    approve(app, "ask", "decisions")
    paste(app, block())
    change(app, "Fly")
    capsys.readouterr()

    assert say(app, "database", "sqlite", *LATER) == 0

    assert last_line(capsys) == MORE_THERE
    assert check(app, "msg_02") == 1


def test_a_sheet_they_skipped_is_no_yes(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty sheet agrees to nothing."""
    skipped = [
        {"id": each["id"], "status": "open", "choice": [], "other": "", "notes": ""}
        for each in ANSWERS
    ]
    data = json.dumps({"sheet": SHEET["id"], "answers": skipped})
    start = f"<!-- decide-answers sheet={SHEET['id']} -->"

    assert paste(app, f"{start}\n```json\n{data}\n```") == 0

    assert last_line(capsys) == NOTHING_PICKED
    assert check(app) == 1


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        (("--message", MESSAGE, "--from", "issue"), "can't say yes for the person"),
        (("--message", MESSAGE), "Say where you read the message, with --from."),
        (("--message", "yes, all of it", "--from", "chat"), "none of its words"),
    ],
)
def test_answers_from_anywhere_else_are_not_saved(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    message: tuple[str, ...],
    problem: str,
) -> None:
    """Anyone can write a block of answers in an issue."""
    assert paste(app, block(), *message) == 1

    assert problem in capsys.readouterr().err
    assert not page_of(app).exists()


def test_a_damaged_record_stops_it_before_anything_is_saved(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Half of it saved would be worse than none."""
    (page_of(app).parent / "state.json").write_text("{", encoding="utf-8")

    assert paste(app, block()) == 1

    assert "state.json is damaged" in capsys.readouterr().err
    assert not page_of(app).exists()


def test_the_record_holds_the_message_and_none_of_its_words(app: Path) -> None:
    """The repo can be public."""
    paste(app, block())

    held = state_of(app)["approvals"]["decisions"]
    assert held["message"] == f"chat:{MESSAGE}"
    assert [*held["files"]] == ["DECISIONS.md"]
