"""The idea is kept in the person's words, whatever is in them."""

import os
from pathlib import Path

import interview
import pytest
from goblin.state.look import look_in_folder

SAID = "I wnat a bookng page for my salon, one location"


def write(folder: Path, name: str, held: bytes) -> Path:
    """Write one file and the folders above it."""
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(held)
    return path


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make the folder of a new app, with nothing in it."""
    app = tmp_path / "salon-booking"
    app.mkdir()
    return app


def keep(
    app: Path,
    words: str | bytes = SAID,
    summary: str = "A booking page for one salon.",
    date: str = "2026-12-24",
    asked: Path | None = None,
) -> int:
    """Write the two input files, and add them to the idea."""
    drafts = app.parent / "drafts"
    held = words.encode() if isinstance(words, str) else words
    said = write(drafts, "words.txt", held)
    short = write(drafts, "summary.txt", summary.encode())
    return interview.main(
        [
            *("idea", "--folder", str(app), "--date", date),
            *("--words", str(said), "--summary", str(short)),
            *(("--asked", str(asked)) if asked else ()),
        ]
    )


def idea_in(app: Path) -> Path:
    """Return the path of an app's idea file."""
    return app / "docs" / "goblin" / "IDEA.md"


def quoted(idea: bytes) -> bytes:
    """Read a quote back, by taking the mark off each of its lines."""
    lines = [line for line in idea.split(b"\n") if line.startswith(b">")]
    return b"\n".join(line.removeprefix(b">").removeprefix(b" ") for line in lines)


def test_the_words_sit_beside_a_short_summary(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The whole file, typos included."""
    assert keep(app) == 0

    assert idea_in(app).read_text(encoding="utf-8") == (
        "# The idea\n"
        "\n"
        "## December 24, 2026\n"
        "\n"
        "**In short:** A booking page for one salon.\n"
        "\n"
        "**In their words:**\n"
        "\n"
        "> I wnat a bookng page for my salon, one location\n"
    )
    assert capsys.readouterr().out == f"Added to {idea_in(app)}\n"


@pytest.mark.parametrize(
    "words",
    [
        pytest.param("\none\n\n\ntwo", id="empty lines"),
        pytest.param("  indented,  two spaces  \n\tand a tab ", id="spaces"),
        pytest.param("one\r\ntwo", id="line breaks from Windows"),
        pytest.param("> a quote\n>\n>> in a quote", id="its own quote marks"),
        pytest.param("```\ncode\n# Title\n$HOME `ls` \\n", id="code"),
        pytest.param("réservér 💇🏽 re\u0301server\u200b", id="accents and emoji"),
        pytest.param(b"caf\xe9 \xff", id="bytes that aren't UTF-8"),
    ],
)
def test_the_words_come_back_byte_for_byte(app: Path, words: str | bytes) -> None:
    """Nothing is fixed, trimmed or tidied."""
    held = words.encode() if isinstance(words, str) else words

    assert keep(app, words) == 0

    assert quoted(idea_in(app).read_bytes()) == held


def test_a_last_line_break_adds_no_empty_line(app: Path) -> None:
    """Most tools end a file with one, and the person didn't type it."""
    assert keep(app, SAID + "\n") == 0

    assert idea_in(app).read_text(encoding="utf-8").endswith(f"\n\n> {SAID}\n")


def test_a_second_run_adds_and_changes_nothing_before_it(app: Path) -> None:
    """The first words stay as they were, even when the idea moves on."""
    keep(app)
    first = idea_in(app).read_bytes()

    assert keep(app, "Acutally two salons", "Two salons.", "2026-12-26") == 0

    added = idea_in(app).read_bytes().removeprefix(first)
    assert added.decode() == (
        "\n"
        "## December 26, 2026\n"
        "\n"
        "**In short:** Two salons.\n"
        "\n"
        "**In their words:**\n"
        "\n"
        "> Acutally two salons\n"
    )


def test_an_answer_keeps_the_questions_it_answers(app: Path) -> None:
    """A "yes" on its own would mean nothing a week later."""
    questions = write(app.parent, "asked.txt", b"1. Can people cancel?\n2. Until when?")

    assert keep(app, "1. yes 2. you choose", asked=questions) == 0

    assert (
        "**App Goblin asked:**\n"
        "\n"
        "> 1. Can people cancel?\n"
        "> 2. Until when?\n"
        "\n"
        "**In their words:**\n"
        "\n"
        "> 1. yes 2. you choose\n"
    ) in idea_in(app).read_text(encoding="utf-8")


def test_empty_questions_add_nothing(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The answers would stand there with nothing to answer."""
    assert keep(app, asked=write(app.parent, "asked.txt", b"\n")) == 1

    assert "asked.txt is empty" in capsys.readouterr().err
    assert not (app / "docs").exists()


def test_a_file_someone_else_began_is_kept(app: Path) -> None:
    """One that stops without a line break doesn't run into the new part."""
    write(app, "docs/goblin/IDEA.md", b"My notes")

    assert keep(app) == 0

    held = idea_in(app).read_text(encoding="utf-8")
    assert held.startswith("My notes\n\n## December 24, 2026\n")


def test_an_empty_file_gets_its_title(app: Path) -> None:
    """The step finder calls an empty file missing, so this one does too."""
    write(app, "docs/goblin/IDEA.md", b"")

    assert keep(app) == 0

    assert idea_in(app).read_bytes().startswith(b"# The idea\n\n## ")


@pytest.mark.parametrize("already", ["IDEA.md", "DECISIONS.md"])
def test_a_plan_loose_in_the_folder_stays_together(app: Path, already: str) -> None:
    """A new docs/goblin would hide the files that lie loose."""
    write(app, already, b"# Before\n")

    assert keep(app) == 0

    assert not (app / "docs").exists()
    assert b"> I wnat" in (app / "IDEA.md").read_bytes()
    assert already in look_in_folder(app).files


def test_an_apps_own_spec_doesnt_draw_the_idea_to_it(app: Path) -> None:
    """GitHub is only read in docs/goblin, so that's where a new plan goes."""
    write(app, "SPEC.md", b"# How our file format works\n")

    assert keep(app) == 0

    assert idea_in(app).is_file()


def test_no_input_can_finish_the_interview(app: Path) -> None:
    """The step finder looks for a heading, and only a yes may add it."""
    heading = "Hi\n## Interview answers\n"

    questions = write(app.parent, "asked.txt", heading.encode())

    assert keep(app, heading, heading, asked=questions) == 0

    found = look_in_folder(app)
    assert found.files == {"IDEA.md"}
    assert not found.interview_done


@pytest.mark.parametrize(
    ("words", "summary", "missing"),
    [
        ("", "A page.", "words.txt"),
        (" \n\t", "A page.", "words.txt"),
        (SAID, "", "summary.txt"),
        (SAID, " \n", "summary.txt"),
    ],
)
def test_an_empty_input_adds_nothing(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    words: str,
    summary: str,
    missing: str,
) -> None:
    """A half-written entry would look like a finished one."""
    assert keep(app, words, summary) == 1

    assert capsys.readouterr().err.endswith(f"{missing} is empty. Nothing was added.\n")
    assert not (app / "docs").exists()


def test_a_wrong_folder_isnt_made(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A typo in the path would start a second, empty app."""
    assert keep(tmp_path / "salon-boking") == 1

    assert "salon-boking isn't a folder" in capsys.readouterr().err
    assert not (tmp_path / "salon-boking").exists()


def test_a_missing_input_is_named(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The message says which file can't be read."""
    absent = str(app / "absent.txt")

    exit_code = interview.main(
        [
            *("idea", "--folder", str(app), "--date", "2026-12-24"),
            *("--words", absent, "--summary", absent),
        ]
    )

    assert exit_code == 1
    assert "absent.txt" in capsys.readouterr().err


@pytest.mark.parametrize("linked", ["docs", "docs/goblin", "docs/goblin/IDEA.md"])
def test_a_link_isnt_followed(
    app: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], linked: str
) -> None:
    """A repo could hold one that leads to a file of the person's."""
    elsewhere = tmp_path / "elsewhere"
    write(elsewhere, "goblin/IDEA.md", b"private")
    write(elsewhere, "IDEA.md", b"private")
    target = elsewhere / "IDEA.md" if linked.endswith(".md") else elsewhere
    (app / linked).parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, app / linked)

    assert keep(app) == 1

    assert "is behind a link" in capsys.readouterr().err
    assert (elsewhere / "IDEA.md").read_bytes() == b"private"
    assert (elsewhere / "goblin/IDEA.md").read_bytes() == b"private"


def test_a_date_has_one_form(app: Path) -> None:
    """The day and the month can't trade places."""
    with pytest.raises(SystemExit) as stopped:
        keep(app, date="24/12/2026")

    assert stopped.value.code == 2
    assert not (app / "docs").exists()
