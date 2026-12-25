"""A pasted block of answers reaches DECISIONS.md with nothing lost."""

import json
import re
from errno import ENOSPC
from pathlib import Path

import decisions
import pytest
from goblin.decide.agreed import NOT_NAMED

from tests.decide.salon import (
    ANSWERS,
    LIST,
    LISTED_NOTE,
    NOTE,
    SHEET,
    apply,
    block,
    changed,
    page_of,
    saved,
)


def test_every_answer_and_note_is_saved(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """People get a page, and the data stays as the block held it."""
    assert apply(app, block()) == 0

    quoted = "\n".join(f"> {line}".rstrip() for line in NOTE.split("\n"))
    page = page_of(app).read_text(encoding="utf-8")
    assert page.startswith("# Decisions\n\n<!-- sheet 2026-12-25-salon, ")
    assert (
        "## Salon Calls\n\n"
        "The options and the case for each are in "
        "[the sheet](decisions/2026-12-25-salon.json).\n\n"
        f"### Where bookings live\n\n**Postgres** (`database`)\n\n{quoted}\n\n"
        "### Reminders\n\n**Email; Other: a phone call** (`reminders`)\n\n"
        "### Payments\n\n**Not settled: At the desk for now** (`payments`)\n\n"
        "Ask again before the first issue that takes money.\n\n"
    ) in page
    assert saved(app) == {"sheet": "2026-12-25-salon", "answers": ANSWERS}
    assert capsys.readouterr().out == (
        f"Saved in {page_of(app)}:\n"
        "- Where bookings live: Postgres\n"
        "- Reminders: Email; Other: a phone call\n"
        "- Payments: Ask me later (At the desk for now)\n"
        "Not settled yet. Use the pick for now, and run the ready command before "
        f"each issue:\n- Payments\n{NOT_NAMED}\n"
    )


def test_the_link_to_the_sheet_works(app: Path) -> None:
    """A reader can open the sheet from the page."""
    apply(app, block())
    page = page_of(app)
    link = re.search(r"\[the sheet\]\((.+)\)", page.read_text(encoding="utf-8"))
    assert link is not None
    assert (page.parent / link[1]).is_file()


def test_a_note_edited_in_the_list_is_kept(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody can tell which note is newer, so both stay and the person is asked."""
    text = block().replace(f"Notes: {LISTED_NOTE}", "Notes: Back it up twice a day")
    assert apply(app, text) == 0
    assert saved(app)["answers"][0]["notes"] == f"{NOTE}\n\nBack it up twice a day"
    assert "> Back it up twice a day\n" in page_of(app).read_text(encoding="utf-8")
    assert (
        "ask which one they mean:\n- Where bookings live\n" in capsys.readouterr().out
    )


def test_a_note_added_to_the_list_is_kept(app: Path) -> None:
    """The page wrote no note there, and the person did."""
    text = block().replace(
        "Ask me later (At the desk for now)\n",
        "Ask me later (At the desk for now)\n- Notes: Ask Ana\n",
    )
    assert apply(app, text) == 0
    assert saved(app)["answers"][2]["notes"] == "Ask Ana"


def test_other_words_are_handed_back(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What isn't an answer is shown with its line, wherever it stands."""
    text = f"Here you go!\n{block()}\nAnd make it blue."
    text = text.replace(
        "Ask me later (At the desk for now)\n",
        "Ask me later (At the desk for now)\nmaybe in spring\n",
    )
    last = text.count("\n") + 1
    assert apply(app, text) == 0
    assert capsys.readouterr().out.endswith(
        "They wrote this too, and it isn't saved anywhere yet:\n"
        "- Line 1: Here you go!\n"
        "- Line 9: maybe in spring\n"
        f"- Line {last}: And make it blue.\n{NOT_NAMED}\n"
    )


def test_a_paste_with_other_line_endings_works(app: Path) -> None:
    """Some apps end lines another way, or push them to the right."""
    text = block().replace("\n", "\r\n   ")
    assert apply(app, text) == 0
    assert saved(app)["answers"] == ANSWERS


def test_an_unanswered_question_shows(app: Path) -> None:
    """A question the person skipped, or left blank, isn't a decision."""
    blank = {"choice": ["__other"], "status": "open"}
    answers = changed(2, choice=[], status="open", for_now=[])
    answers[0] = answers[0] | blank
    text = block(answers).replace(
        "): Ask me later (At the desk for now)", "): no answer"
    )
    text = text.replace("): Postgres", "): Other: (blank)")
    assert apply(app, text) == 0
    page = page_of(app).read_text(encoding="utf-8")
    assert "**Not settled: no answer** (`payments`)" in page
    assert "**Not settled: Other: (blank)** (`database`)" in page


def damage(old: str, new: str) -> str:
    """Return the block with some of its words changed."""
    assert old in block()
    return block().replace(old, new, 1)


WHOLE = block().count("\n") + 1
DATABASE, REMINDERS, PAYMENTS = 14, 23, 33


@pytest.mark.parametrize(
    ("text", "line", "words"),
    [
        ("just words", 1, "isn't a block of answers"),
        (f"{block()}\n{block()}", WHOLE + 1, "a second block starts here"),
        (LIST.rstrip(), 7, "ends before its data starts"),
        (block().removesuffix("\n```"), WHOLE - 1, "ends inside its data"),
        (damage('"status": "deferred",', '"status": "defer'), PAYMENTS + 1, "broken"),
        (damage('"sheet": "2026', '"sheet": "2025'), 11, "isn't for the sheet"),
        (block({}), 10, "no list of answers"),
        (block(["words"]), 10, "part of this answer is missing"),
        (damage('"status": "deferred",', ""), PAYMENTS, "part of this answer"),
        (block(changed(2, notes=3)), PAYMENTS, "isn't made of words"),
        (block(changed(2, choice="card")), PAYMENTS, "isn't made of words"),
        (block(changed(2, id="paying")), PAYMENTS, "doesn't ask about paying"),
        (block([*ANSWERS[:2], ANSWERS[1]]), REMINDERS, "reminders is answered twice"),
        (block(ANSWERS[:2]), 34, "nothing is said about Payments"),
        (block(changed(0, choice=["mongo"])), DATABASE, "mongo isn't one of its"),
        (
            block(changed(0, choice=["postgres", "sqlite"])),
            DATABASE,
            "Where bookings live: it has more than one choice",
        ),
        (
            block(changed(1, choice=["email", "__defer"])),
            REMINDERS,
            "Reminders: it has more than one choice",
        ),
        (block(changed(2, for_now=["cash"])), PAYMENTS, "cash isn't one of its"),
        (block(changed(2, for_now=[])), PAYMENTS, "the pick for now doesn't fit"),
        (block(changed(0, for_now=["sqlite"])), DATABASE, "the pick for now"),
        (block(changed(2, for_now="none")), PAYMENTS, "isn't made of words"),
        (block(changed(2, status="decided")), PAYMENTS, '"decided" doesn\'t fit'),
        (
            damage("(`database`): Postgres", "(`database`): SQLite file"),
            4,
            'the list says "SQLite file", and the data further down says "Postgres"',
        ),
    ],
)
def test_a_damaged_block_is_refused_with_its_line(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    text: str,
    line: int,
    words: str,
) -> None:
    """Nothing is saved, and the person hears where to look."""
    before = sorted(app.rglob("*"))
    assert apply(app, text) == 1
    problem = capsys.readouterr().err
    assert problem.startswith(f"Line {line}: ")
    assert words in problem
    assert sorted(app.rglob("*")) == before


def test_new_answers_replace_the_old_ones(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The words around the sheet's part stay byte for byte."""
    page = page_of(app)
    page.write_bytes(b"# Ours\r\n\r\n| Date | Choice |\r\n\r\n\r\n")
    apply(app, block())
    page.write_bytes(page.read_bytes() + b"Written later, no last line")
    capsys.readouterr()

    answers = changed(0, choice=["sqlite"], notes="")
    text = block(answers).replace("): Postgres", "): SQLite file")
    text = text.replace(f"   - Notes: {LISTED_NOTE}\n", "")
    assert apply(app, text) == 0

    held = page.read_bytes()
    assert held.startswith(b"# Ours\r\n\r\n| Date | Choice |\r\n\r\n\r\n<!-- sheet")
    assert held.endswith(b" -->\nWritten later, no last line")
    assert held.count(b"## Salon Calls") == 1
    assert b"**SQLite file**" in held
    assert b"**Postgres**" not in held
    assert (
        "Changed since the last time:\n"
        f'- Where bookings live: it was Postgres, with the note "{NOTE}"\n'
    ) in capsys.readouterr().out


def test_answering_a_skipped_question_shows_as_a_change(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A saved "no answer" is a state too. A question never asked isn't one."""
    skipped = block(changed(2, choice=[], status="open", for_now=[]))
    later = "Ask me later (At the desk for now)"
    assert apply(app, skipped.replace(later, "no answer")) == 0
    assert "Changed since" not in capsys.readouterr().out
    assert apply(app, block()) == 0
    changes = "Changed since the last time:\n- Payments: it was no answer\n"
    assert changes in capsys.readouterr().out


def test_saving_the_same_answers_changes_nothing(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A second paste is harmless, even after git changed the line endings."""
    apply(app, block())
    first = page_of(app).read_bytes()
    page_of(app).write_bytes(first.replace(b"\n", b"\r\n"))
    assert apply(app, block()) == 0
    assert page_of(app).read_bytes().replace(b"\r\n", b"\n") == first
    assert "Changed" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("**Postgres**", "**Postgres 18**"),
        ("<!-- end of sheet 2026-12-25-salon", "<!-- x"),
    ],
)
def test_a_part_changed_by_hand_is_left_alone(
    app: Path, capsys: pytest.CaptureFixture[str], old: str, new: str
) -> None:
    """Someone's own words are worth more than a tidy file."""
    apply(app, block())
    page = page_of(app)
    page.write_text(page.read_text(encoding="utf-8").replace(old, new), "utf-8")
    before, data = page.read_bytes(), saved(app)
    assert apply(app, block(changed(2, notes="In spring"))) == 1
    assert (page.read_bytes(), saved(app)) == (before, data)
    assert "was changed by hand" in capsys.readouterr().err


def test_two_sheets_share_the_page(app: Path) -> None:
    """A second sheet gets a part of its own."""
    apply(app, block())
    first = page_of(app).read_text(encoding="utf-8")
    source = json.dumps(SHEET | {"id": "later-calls", "title": "Later Calls"})
    (app / "docs/goblin/decisions/later-calls.json").write_text(source, "utf-8")
    assert apply(app, block().replace("2026-12-25-salon", "later-calls")) == 0
    page = page_of(app).read_text(encoding="utf-8")
    assert page.startswith(first)
    assert "## Later Calls" in page


@pytest.mark.parametrize(
    ("source", "words"),
    [
        (None, "Save the sheet's source there first"),
        ("{broken", "can't be read as a sheet"),
        ("[]", "can't be read as a sheet"),
        (json.dumps(SHEET | {"id": "another"}), "holds another sheet, another"),
    ],
)
def test_the_sheet_has_to_be_there(
    app: Path, capsys: pytest.CaptureFixture[str], source: str | None, words: str
) -> None:
    """Without the sheet nobody can tell a whole block from a damaged one."""
    path = app / "docs/goblin/decisions/2026-12-25-salon.json"
    path.unlink()
    if source is not None:
        path.write_text(source, encoding="utf-8")
    assert apply(app, block()) == 1
    assert words in capsys.readouterr().err


def test_broken_saved_answers_stop_the_save(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The last answers can't be compared, so they aren't replaced either."""
    path = app / "docs/goblin/decisions/2026-12-25-salon.answers.json"
    path.write_text("{}", encoding="utf-8")
    assert apply(app, block()) == 1
    assert "can't be read" in capsys.readouterr().err
    assert not page_of(app).exists()


@pytest.mark.parametrize("name", ["DECISIONS.md", "2026-12-25-salon.answers.json"])
def test_a_save_that_fails_changes_neither_file(
    app: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """The page and the data never tell two stories."""
    apply(app, block())
    before = {path: path.read_bytes() for path in app.rglob("*") if path.is_file()}
    write = Path.write_bytes

    def fill_the_disk(path: Path, held: bytes) -> int:
        """Run out of space halfway through one file."""
        if name in path.name:
            write(path, held[:10])
            raise OSError(ENOSPC, "full")
        return write(path, held)

    pasted = app.parent / "pasted.md"
    pasted.write_text(block(changed(1, notes="New")), encoding="utf-8")
    monkeypatch.setattr(Path, "write_bytes", fill_the_disk)
    options = ["apply", "--folder", str(app), "--block", str(pasted)]
    assert decisions.main(options) == 1
    after = {path: path.read_bytes() for path in app.rglob("*") if path.is_file()}
    assert after == before
