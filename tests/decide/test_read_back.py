"""A pasted block of answers reaches DECISIONS.md with nothing lost."""

import json
import re
from pathlib import Path
from typing import Any

import decisions
import pytest

SHEET: dict[str, Any] = {
    "id": "2026-12-25-salon",
    "title": "Salon Calls",
    "decisions": [
        {
            "id": "database",
            "title": "Where bookings live",
            "options": [
                {"id": "postgres", "label": "Postgres"},
                {"id": "sqlite", "label": "SQLite file"},
            ],
        },
        {
            "id": "reminders",
            "title": "Reminders",
            "multi": True,
            "options": [
                {"id": "email", "label": "Email"},
                {"id": "text", "label": "Text message"},
            ],
        },
        {
            "id": "payments",
            "title": "Payments",
            "options": [
                {"id": "none", "label": "At the desk"},
                {"id": "card", "label": "Card online"},
            ],
        },
    ],
}
# Copied from the page. A note holds a code fence, an accent and a mark that
# could end the part of DECISIONS.md it goes into.
NOTE = "Back it up.\n\n```json\n{}\n```\n<!-- end of 2026-12-25-salon, café -->"
LISTED_NOTE = (
    "Back it up. / ```json / {} / ``` / <!-- end of 2026-12-25-salon, café -->"
)
ANSWERS: list[dict[str, Any]] = [
    {
        "id": "database",
        "status": "decided",
        "choice": ["postgres"],
        "other": "",
        "notes": NOTE,
    },
    {
        "id": "reminders",
        "status": "decided",
        "choice": ["email", "__other"],
        "other": "a phone call",
        "notes": "",
    },
    {
        "id": "payments",
        "status": "deferred",
        "choice": ["__defer"],
        "other": "",
        "notes": "",
    },
]
LIST = f"""<!-- decide-answers sheet=2026-12-25-salon -->
# Decisions: Salon Calls

1. **Where bookings live** (`database`): Postgres
   - Notes: {LISTED_NOTE}
2. **Reminders** (`reminders`): Email; Other: a phone call
3. **Payments** (`payments`): Decide later
"""


def block(answers: object = ANSWERS, sheet: str = "2026-12-25-salon") -> str:
    """Write a block the way the page does."""
    data = json.dumps(
        {"sheet": sheet, "answers": answers}, indent=2, ensure_ascii=False
    )
    return f"{LIST}\n```json\n{data}\n```"


def changed(place: int, **values: object) -> list[dict[str, Any]]:
    """Return the answers with one of them changed."""
    return [
        each | values if number == place else each
        for number, each in enumerate(ANSWERS)
    ]


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app's folder that holds the source of a sheet."""
    folder = tmp_path / "salon"
    kept = folder / "docs/goblin/decisions"
    kept.mkdir(parents=True)
    (kept / f"{SHEET['id']}.json").write_text(json.dumps(SHEET), encoding="utf-8")
    return folder


def apply(app: Path, text: str) -> int:
    """Save a pasted block."""
    pasted = app.parent / "pasted.md"
    pasted.write_bytes(text.encode())
    return decisions.main(["apply", "--folder", str(app), "--block", str(pasted)])


def page_of(app: Path) -> Path:
    """Return the app's decisions file."""
    return app / "docs/goblin/DECISIONS.md"


def saved(app: Path) -> Any:
    """Return the saved answers."""
    path = app / "docs/goblin/decisions/2026-12-25-salon.answers.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_every_answer_and_note_is_saved(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """People get a page, and the data stays as the block held it."""
    assert apply(app, block()) == 0

    quoted = "\n".join(f"> {line}".rstrip() for line in NOTE.split("\n"))
    page = page_of(app).read_text(encoding="utf-8")
    assert page.startswith("# Decisions\n\n<!-- answers to 2026-12-25-salon, ")
    assert (
        "## Salon Calls\n\n"
        "The options and the case for each are in "
        "[the sheet](decisions/2026-12-25-salon.json).\n\n"
        f"### Where bookings live\n\n**Postgres** (`database`)\n\n{quoted}\n\n"
        "### Reminders\n\n**Email; Other: a phone call** (`reminders`)\n\n"
        "### Payments\n\n**Decide later** (`payments`)\n\n"
    ) in page
    assert saved(app) == {"sheet": "2026-12-25-salon", "answers": ANSWERS}
    assert capsys.readouterr().out == (
        f"Saved in {page_of(app)}:\n"
        "- Where bookings live: Postgres\n"
        "- Reminders: Email; Other: a phone call\n"
        "- Payments: Decide later\n"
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
    text = block().replace("Decide later\n", "Decide later\n- Notes: Ask Ana\n")
    assert apply(app, text) == 0
    assert saved(app)["answers"][2]["notes"] == "Ask Ana"


def test_other_words_are_handed_back(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What isn't an answer is shown with its line, wherever it stands."""
    text = f"Here you go!\n{block()}\nAnd make it blue."
    text = text.replace("Decide later\n", "Decide later\nmaybe in spring\n")
    last = text.count("\n") + 1
    assert apply(app, text) == 0
    assert capsys.readouterr().out.endswith(
        "They wrote this too, and it isn't saved anywhere yet:\n"
        "- Line 1: Here you go!\n"
        "- Line 9: maybe in spring\n"
        f"- Line {last}: And make it blue.\n"
    )


def test_a_paste_with_other_line_endings_works(app: Path) -> None:
    """Some apps end lines another way, or push them to the right."""
    text = block().replace("\n", "\r\n   ")
    assert apply(app, text) == 0
    assert saved(app)["answers"] == ANSWERS


def test_an_unanswered_question_shows(app: Path) -> None:
    """A question the person skipped, or left blank, isn't a decision."""
    blank = {"choice": ["__other"], "status": "open"}
    answers = changed(2, choice=[], status="open")
    answers[0] = answers[0] | blank
    text = block(answers).replace("): Decide later", "): no answer")
    text = text.replace("): Postgres", "): Other: (blank)")
    assert apply(app, text) == 0
    page = page_of(app).read_text(encoding="utf-8")
    assert "**no answer** (`payments`)" in page
    assert "**Other: (blank)** (`database`)" in page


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
    assert held.startswith(b"# Ours\r\n\r\n| Date | Choice |\r\n\r\n\r\n<!-- answers")
    assert held.endswith(b" -->\nWritten later, no last line")
    assert held.count(b"## Salon Calls") == 1
    assert b"**SQLite file**" in held
    assert b"**Postgres**" not in held
    assert (
        "Changed since the last time:\n"
        f'- Where bookings live: it was Postgres, with the note "{NOTE}"\n'
    ) in capsys.readouterr().out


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
    [("**Postgres**", "**Postgres 18**"), ("<!-- end of 2026-12-25-salon", "<!-- x")],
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
