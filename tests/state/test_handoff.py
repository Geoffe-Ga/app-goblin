"""The note that a thread leaves behind is short, and safe to publish."""

import json
from pathlib import Path
from typing import Any

import handoff
import pytest
from goblin.state.handoff import LONGEST_LINE, MOST_LINES

DRAFT: dict[str, Any] = {
    "done": ["The booking form saves a visit (#12)."],
    "open": ["Reminders (#13).", "The list of visits (#14)."],
    "tried": ["Sending mail from the page. The browser blocks it."],
    "next": "Build #13 with a failing test first.",
}
PAGE = """\
# Handoff note

## Done

- The booking form saves a visit (#12).

## Open

- Reminders (#13).
- The list of visits (#14).

## Tried

- Sending mail from the page. The browser blocks it.

## Next

Build #13 with a failing test first.
"""


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app with a place for its plan."""
    app = tmp_path / "salon-booking"
    (app / "docs" / "goblin").mkdir(parents=True)
    return app


def note_in(app: Path) -> Path:
    """Return the path of an app's note."""
    return app / "docs" / "goblin" / "HANDOFF.md"


def write(app: Path, draft: object) -> int:
    """Hand in a draft."""
    path = app.parent / "draft.json"
    path.write_text(json.dumps(draft), encoding="utf-8")
    return handoff.main(["write", "--folder", str(app), "--note", str(path)])


def test_the_note_has_four_parts(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The person sees the same words that the next thread will."""
    assert write(app, DRAFT) == 0

    assert note_in(app).read_text(encoding="utf-8") == PAGE
    assert capsys.readouterr().out == f"Saved in {note_in(app)}\n\n{PAGE}"
    assert [path.name for path in note_in(app).parent.iterdir()] == ["HANDOFF.md"]


def test_an_empty_part_says_so(app: Path) -> None:
    """A part that's missing would look like one that was forgotten."""
    write(app, DRAFT | {"tried": []})

    assert "## Tried\n\nNothing.\n" in note_in(app).read_text(encoding="utf-8")


def test_a_new_note_replaces_the_last_one(app: Path) -> None:
    """The next thread needs one answer, and git keeps the old notes."""
    write(app, DRAFT)
    # A write that was cut off can leave its draft behind.
    note_in(app).with_name("HANDOFF.md.new").write_text("# Hand", encoding="utf-8")

    assert write(app, DRAFT | {"done": ["Reminders (#13)."]}) == 0

    held = note_in(app).read_text(encoding="utf-8")
    assert "- Reminders (#13)." in held
    assert "(#12)" not in held


def test_a_line_break_cant_start_a_part(app: Path) -> None:
    """Words from an issue could bring a heading in."""
    write(app, DRAFT | {"next": "Build #13.\n\n## Done\n\n- Everything"})

    held = note_in(app).read_text(encoding="utf-8")
    assert held.endswith("## Next\n\nBuild #13. ## Done - Everything\n")


@pytest.mark.parametrize(
    "line, kind",
    [
        ("Used ghp_" + "a1" * 18, "a GitHub token"),
        ("API_KEY=" + "q7w8e9r1t2y3u4i5", "what looks like a key or a password"),
        ("Asked sam@salon.test about it", "an email address"),
        ("Asked sam@example.com.au about it", "an email address"),
        ("Asked sam@my-example.com about it", "an email address"),
        ("Asked git@salon.test about it", "an email address"),
        ("Call +44 20 7946 0958 first", "a phone number"),
        ("Call (555) 555-0142 first", "a phone number"),
        ("Call 555-555-0142 first", "a phone number"),
        ("Fine\u200b", "a character that can't be seen"),
    ],
)
@pytest.mark.parametrize("part", ["tried", "next"])
def test_what_others_must_not_read_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str], part: str, line: str, kind: str
) -> None:
    """The last note stays, and the answer never repeats what it found."""
    write(app, DRAFT)
    capsys.readouterr()

    assert write(app, DRAFT | {part: line if part == "next" else ["Fine", line]}) == 1

    where = "The next act" if part == "next" else 'Line 2 of "tried"'
    assert capsys.readouterr() == (
        "",
        f"{where} holds {kind}. Leave it out, because others can read the note. "
        "Nothing was changed.\n",
    )
    assert note_in(app).read_text(encoding="utf-8") == PAGE


@pytest.mark.parametrize(
    "line",
    [
        "Merged #12 on 2026-12-24 at 10:15.",
        "Cloned git@github.com:o/r.git at 1a2b3c4d5e6f7081.",
        "Cloned ssh://git@github.com/o/r.",
        "Signs in as ann@example.com, a made-up person.",
        "Signs in as ann@mail.example.com.",
        "Version 3.11.4 of 1234567890 rows.",
        "\u05e9\u05dc\u05d5\u05dd \U0001f469\u200d\U0001f52c",
    ],
)
def test_ordinary_words_pass(app: Path, line: str) -> None:
    """A check that stops too much would be worked around."""
    assert write(app, DRAFT | {"done": [line]}) == 0

    assert f"- {line}\n" in note_in(app).read_text(encoding="utf-8")


def test_a_note_stays_short(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Nobody reads a long one, and the limits themselves are allowed."""
    fits = ["x" * LONGEST_LINE] * MOST_LINES

    assert write(app, DRAFT | {"done": fits}) == 0
    assert write(app, DRAFT | {"done": [*fits, "x"]}) == 1
    assert '"done" has 11 lines. Keep the 10' in capsys.readouterr().err
    assert write(app, DRAFT | {"next": "x" * (LONGEST_LINE + 1)}) == 1
    assert "The next act has 301 characters." in capsys.readouterr().err


@pytest.mark.parametrize(
    "draft",
    [
        [],
        {"done": [], "open": [], "tried": []},
        DRAFT | {"approved": ["Scope"]},
        DRAFT | {"done": "All of it"},
        DRAFT | {"done": [1]},
        DRAFT | {"next": None},
    ],
)
def test_a_draft_with_other_parts_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str], draft: object
) -> None:
    """There's no place for a yes in a note."""
    assert write(app, draft) == 1

    assert 'A note has "done", "open" and "tried"' in capsys.readouterr().err
    assert not note_in(app).exists()


def test_an_empty_line_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A thread always knows what comes next, even if it's to ask."""
    assert write(app, DRAFT | {"next": " \n"}) == 1

    assert capsys.readouterr().err == "The next act is empty. Nothing was changed.\n"


@pytest.mark.parametrize("held", ["", "{", "[" * 100_000])
def test_a_damaged_draft_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str], held: str
) -> None:
    """The reason names the file and leaves its words out."""
    draft = app.parent / "draft.json"
    draft.write_text(held, encoding="utf-8")

    assert handoff.main(["write", "--folder", str(app), "--note", str(draft)]) == 1

    said = f"{draft} isn't JSON. Nothing was changed.\n"
    assert capsys.readouterr().err == said


def test_a_plan_that_lies_loose_is_not_hidden(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A new docs/goblin would win over the files beside it."""
    note_in(app).parent.rmdir()
    (app / "IDEA.md").write_text("# The idea\n", encoding="utf-8")

    assert write(app, DRAFT) == 1

    assert "The plan lies loose in" in capsys.readouterr().err
    assert not note_in(app).parent.exists()


def test_an_app_with_no_plan_gets_a_place_for_the_note(app: Path) -> None:
    """A rescue can stop before there's any plan."""
    note_in(app).parent.rmdir()

    assert write(app, DRAFT) == 0

    assert note_in(app).is_file()


def test_a_wrong_folder_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A typo would leave the note where nobody looks."""
    wrong = app.parent / "salon"

    assert write(wrong, DRAFT) == 1

    said = f"{wrong} isn't a folder. Nothing was changed.\n"
    assert capsys.readouterr().err == said
    assert not wrong.exists()


def test_a_link_is_not_followed(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """It could lead to any file on this computer."""
    other = app.parent / "other.md"
    other.write_text("Mine", encoding="utf-8")
    note_in(app).symlink_to(other)

    assert write(app, DRAFT) == 1

    assert "is behind a link" in capsys.readouterr().err
    assert other.read_text(encoding="utf-8") == "Mine"


def test_a_folder_that_is_a_link_is_not_followed(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The note would replace a file in somebody's other project."""
    other = app.parent / "other"
    other.mkdir()
    note_in(app).parent.rmdir()
    note_in(app).parent.symlink_to(other, target_is_directory=True)

    assert write(app, DRAFT) == 1

    assert "is behind a link" in capsys.readouterr().err
    assert not [*other.iterdir()]
