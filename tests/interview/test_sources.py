"""Every answer shows what it rests on, and a clash is one question."""

import json
import re
import shlex
from pathlib import Path
from typing import Any

import interview
import pytest
from goblin.interview.answers import TOPICS
from goblin.interview.sources import numbers_in

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview"
WHO = TOPICS[0]


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make the folder of a new app, with nothing in it."""
    app = tmp_path / "salon-booking"
    app.mkdir()
    return app


def idea_in(app: Path) -> str:
    """Return an app's idea file."""
    return (app / "docs" / "goblin" / "IDEA.md").read_text(encoding="utf-8")


def keep(app: Path, words: str, *source: str) -> int:
    """Add words from one source to the idea."""
    said = app.parent / "words.txt"
    said.write_text(words, encoding="utf-8")
    return interview.main(
        [
            *("idea", "--folder", str(app), "--date", "2026-12-24"),
            *("--words", str(said), "--summary", str(said), *source),
        ]
    )


def play_back(app: Path, *sources: dict[str, Any]) -> int:
    """Play back an answer that rests on these sources. The others are guesses."""
    first = {"topic": WHO, "text": "Customers.", "guess": False}
    guesses = [{"topic": each, "text": "x", "guess": True} for each in TOPICS[1:]]
    drafted = app.parent / "answers.json"
    drafted.write_text(
        json.dumps([first | {"sources": [*sources]}, *guesses]), encoding="utf-8"
    )
    return interview.main(["playback", "--folder", str(app), "--answers", str(drafted)])


def heard(place: str, said: str, **more: Any) -> dict[str, Any]:
    """Return one source."""
    return {"from": place, "said": said} | more


def fill(app: Path) -> None:
    """Add words from the chat, a call, a document and a picture."""
    keep(app, "It's for 1,000 people")
    keep(app, "um for a thousand people", "--from", "voice")
    keep(
        app,
        f'- **{WHO}:** Ten. (plan.pdf, line 3: "About 10 users a day")',
        *("--from", "document", "--name", "plan.pdf"),
    )
    keep(app, "A list of 3 chairs", "--from", "picture", "--name", "sketch.jpg")


def test_every_source_is_a_marked_part_of_one_file(app: Path) -> None:
    """Nobody has to look in four places, or wonder who said it."""
    fill(app)

    above = re.findall(r"^\*\*(?!In short)(.+):\*\*$", idea_in(app), re.MULTILINE)

    assert above == [
        "In their words",
        "In their words, said out loud",
        "From a document, plan.pdf",
        "From a picture, sketch.jpg",
    ]


@pytest.mark.parametrize(
    ("source", "place"),
    [
        (heard("chat", "It\u2019s for 1,000 PEOPLE"), "chat"),
        (heard("voice", "for a thousand  people"), "voice"),
        (heard("plan.pdf, line 3", "About 10 users"), "plan.pdf, line 3"),
        (heard("sketch.jpg", "3 chairs"), "sketch.jpg"),
    ],
)
def test_each_answer_says_where_it_came_from(
    app: Path, capsys: pytest.CaptureFixture[str], source: dict[str, Any], place: str
) -> None:
    """The person sees it, and so does whoever reads the plan later."""
    fill(app)

    assert play_back(app, source) == 0

    line = f"- **A1. {WHO}:** Customers. *(from {place})*\n"
    assert line in capsys.readouterr().out
    assert line in idea_in(app)


def test_two_sources_that_agree_are_both_named(app: Path) -> None:
    """A thousand is 1,000, however it's written."""
    fill(app)
    sources = (heard("chat", "1,000 people"), heard("voice", "a thousand people"))

    assert play_back(app, *sources) == 0

    assert "*(from chat and voice)*" in idea_in(app)


def test_ten_users_in_a_document_and_a_thousand_in_chat_is_one_question(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing is written until they've said which one holds."""
    fill(app)
    before = idea_in(app)
    document = heard("plan.pdf, line 3", "About 10 users a day")
    capsys.readouterr()

    assert play_back(app, document, heard("chat", "for 1,000 people")) == 1

    printed = capsys.readouterr().err
    assert re.findall(r"^- .*$", printed, re.MULTILINE) == [
        f'- {WHO}: plan.pdf, line 3 says "About 10 users a day" and chat says '
        '"for 1,000 people". Which holds?'
    ]
    assert "don't pick one yourself" in printed
    assert idea_in(app) == before


def test_what_they_chose_goes_on_and_the_other_stays_visible(app: Path) -> None:
    """Someone who remembers the old number can see that it was turned down."""
    fill(app)
    document = heard("plan.pdf, line 3", "About 10 users", holds=False)

    assert play_back(app, heard("chat", "1,000 people"), document) == 0

    assert (
        "Customers. *(from chat; plan.pdf, line 3 said something else)*\n"
        in idea_in(app)
    )


def test_three_sources_with_the_same_clash_are_still_one_question(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person answers once."""
    fill(app)
    sources = [
        heard("chat", "1,000 people"),
        heard("voice", "a thousand people"),
        heard("plan.pdf", "10 users"),
    ]
    capsys.readouterr()

    assert play_back(app, *sources) == 1

    assert capsys.readouterr().err.count("Which holds?") == 1


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(heard("chat", "2,000 people"), id="nobody said it"),
        pytest.param(heard("chat", "About 10 users"), id="the document said it"),
        pytest.param(heard("plan.pdf", "3 chairs"), id="the picture showed it"),
        pytest.param(heard("plan", "About 10 users"), id="half a name"),
        pytest.param(heard("chat", "How many people?"), id="the goblin asked it"),
        pytest.param(heard("chat", "In their words"), id="the file's own words"),
    ],
)
def test_words_that_the_source_doesnt_hold_are_refused(
    app: Path, capsys: pytest.CaptureFixture[str], source: dict[str, Any]
) -> None:
    """An answer nobody gave would look like theirs from here on."""
    fill(app)
    asked = app.parent / "asked.txt"
    asked.write_text("How many people?", encoding="utf-8")
    keep(app, "lots", "--asked", str(asked))
    before = idea_in(app)

    assert play_back(app, source) == 1

    reason = capsys.readouterr().err
    assert f'{WHO}: IDEA.md has no "{source["said"]}" from {source["from"]}.' in reason
    assert idea_in(app) == before


@pytest.mark.parametrize(
    ("sources", "reason"),
    [
        ((), 'Give each source "from"'),
        (("chat",), 'Give each source "from"'),
        (({"from": "chat"},), 'Give each source "from"'),
        ((heard("chat", " "),), 'Give each source "from"'),
        ((heard("chat", "people", holds="no"),), 'Give each source "from"'),
        ((heard("chat", "people", sure=True),), 'Give each source "from"'),
        ((heard("ch*at", "people"),), "A name can't hold a *"),
        ((heard("chat", "people", holds=False),), "At least one source has to hold."),
    ],
)
def test_a_damaged_source_changes_nothing(
    app: Path, capsys: pytest.CaptureFixture[str], sources: Any, reason: str
) -> None:
    """The message says what to repair."""
    fill(app)
    before = idea_in(app)

    assert play_back(app, *sources) == 1

    assert reason in capsys.readouterr().err
    assert idea_in(app) == before


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ({"guess": False}, "Say where the answer came from"),
        ({"guess": True, "sources": [heard("chat", "x")]}, "A guess has no sources."),
    ],
)
def test_an_answer_is_a_guess_or_has_a_source(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    answer: dict[str, Any],
    reason: str,
) -> None:
    """Otherwise nobody could tell which of the two it is."""
    fill(app)
    drafted = app.parent / "answers.json"
    drafted.write_text(
        json.dumps([{"topic": WHO, "text": "x"} | answer]), encoding="utf-8"
    )

    exit_code = interview.main(
        ["playback", "--folder", str(app), "--answers", str(drafted)]
    )

    assert exit_code == 1
    assert f"{WHO}: {reason}" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (("--from", "document"), "Give the document or picture a --name"),
        (("--from", "picture", "--name", " "), "Give the document or picture a --name"),
        (("--from", "document", "--name", "Chat"), 'it can\'t be "chat" or "voice"'),
        (("--from", "document", "--name", "a*b"), "A name can't hold a *"),
    ],
)
def test_a_source_that_couldnt_be_told_apart_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str], source: tuple[str, ...], reason: str
) -> None:
    """A document called "chat" would speak for the person."""
    assert keep(app, "10 users", *source) == 1

    assert reason in capsys.readouterr().err
    assert not (app / "docs").exists()


@pytest.mark.parametrize("line", ["", ", line 3"])
def test_a_long_name_still_matches(app: Path, line: str) -> None:
    """The idea file cuts it, and the person may well call it that."""
    name = "Plan for the salon page that Bea wrote last spring, second version.docx"
    keep(app, "10 users", "--from", "document", "--name", name)

    assert play_back(app, heard(f"{name}{line}", "10 users")) == 0
    assert play_back(app, heard(f"Another {name}", "10 users")) == 1


def test_a_name_cant_bring_a_heading_in(app: Path) -> None:
    """The next step would open without a yes."""
    name = "plan\n## Interview answers\n"

    assert keep(app, "10 users", "--from", "document", "--name", name) == 0

    assert "**From a document, plan ## Interview answers:**\n" in idea_in(app)


@pytest.mark.parametrize(
    ("said", "numbers"),
    [
        ("about 10 users", {10}),
        ("1,000 people, 3.5 stars", {1000, 3.5}),
        ("a thousand people", {1000}),
        ("ten thousand", {10_000}),
        ("10 thousand", {10_000}),
        ("a hundred and fifty", {150}),
        ("two thousand five hundred", {2500}),
        ("two hundred and ten thousand", {210_000}),
        ("three hundred twenty five", {325}),
        ("a million two hundred thousand", {1_200_000}),
        ("twenty five or a dozen", {25, 12}),
        ("two three people, ten and twenty", {2, 3, 10, 20}),
        ("rooms 20 5 and 1000 45", {20, 5, 1000, 45}),
        ("one of us, anyone", set()),
        ("twenty one, twenty-one users", {21}),
        ("a hundred and one", {101}),
        ("ten, one of them mine", {10}),
        ("one thousand", {1000}),
        ("rooms 10,20 and 3,4,5", {10, 20, 3, 4, 5}),
        ("1,234,567.5", {1_234_567.5}),
    ],
)
def test_numbers_are_the_same_in_digits_and_words(
    said: str, numbers: set[float]
) -> None:
    """Speech software writes them both ways."""
    assert numbers_in(said) == numbers


@pytest.mark.parametrize(
    ("first", "second", "clash"),
    [
        ("10 users", "10 users and 3 chairs", False),
        ("10 users and 3 chairs", "10 users and 4 chairs", True),
        ("a few users", "10 users", False),
    ],
)
def test_only_numbers_that_cant_both_be_right_are_a_clash(
    app: Path, first: str, second: str, clash: bool
) -> None:
    """A question about nothing costs one of their five."""
    keep(app, first)
    keep(app, second, "--from", "voice")

    assert play_back(app, heard("chat", first), heard("voice", second)) == clash


def test_two_numbers_from_one_place_arent_a_clash(app: Path) -> None:
    """One person can say two things that are both right."""
    keep(app, "15 min apart, in 2 rooms")

    assert play_back(app, heard("chat", "15 min"), heard("chat", "2 rooms")) == 0


def test_someone_who_changes_their_mind_is_claudes_to_notice(app: Path) -> None:
    """The script can't tell this from two numbers that are both right."""
    keep(app, "10 users")
    keep(app, "no, 20 users")
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    assert play_back(app, heard("chat", "10 users"), heard("chat", "20 users")) == 0
    assert "a person who says 10 now and said 20 before" in skill


def test_a_name_of_three_dots_matches_nothing_else(app: Path) -> None:
    """It looks like the end of a long name, and there's no start to compare."""
    keep(app, "10 users", "--from", "document", "--name", "...")

    assert play_back(app, heard("...", "10 users")) == 0
    assert play_back(app, heard("chat", "10 users")) == 1


def test_the_skill_names_options_that_the_script_takes() -> None:
    """The example is what gets copied."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    needed = "idea --folder a --words w --summary s --date 2026-12-24 "
    options = re.findall(r"`(--from (?:voice|document|picture)[^`]*)`", text)

    kinds = [
        interview.build_parser().parse_args(shlex.split(needed + each)).kind.value
        for each in options
    ]

    assert kinds == ["voice", "document", "picture"]
    assert '`"holds": false`' in text


def answer(app: Path, *letters: str) -> None:
    """Save answers that are only a letter, each with its question."""
    for letter in letters:
        question = app.parent / "question.txt"
        question.write_text("A. Any time, B. The evening before, C. By phone", "utf-8")
        keep(app, letter, "--asked", str(question))


def test_a_letter_counts_with_the_question_it_answers(app: Path) -> None:
    """Most people answer with one, and it's as much theirs as a sentence."""
    keep(app, "A page for 10 customers a day")
    answer(app, "b", "C.", "B, because of mornings")

    assert play_back(app, heard("chat, question 3", "B")) == 0

    assert "Customers. *(from chat)*\n" in idea_in(app)


def test_two_answers_in_one_chat_arent_two_sources(app: Path) -> None:
    """ "Two altos" and "at 7" can both be right, whichever question they answer."""
    answer(app, "only 2 altos came", "i find out at 7")
    both = (heard("chat, question 1", "2 altos"), heard("chat, question 2", "at 7"))

    assert play_back(app, *both) == 0

    assert "Customers. *(from chat)*\n" in idea_in(app)


@pytest.mark.parametrize(
    ("words", "letter", "theirs"),
    [
        ("B", "B", True),
        ("b.", "B", True),
        ("B because of mornings", "b", True),
        ("A, it's simpler", "A", True),
        (" a) ", "A", True),
        ("why?\nC", "C", True),
        ("I want a page", "A", False),
        ("A page would do", "A", False),
        ("I want a page", "I", False),
        ("not B", "B", False),
        ("by then", "B", False),
        ("", "B", False),
    ],
)
def test_a_letter_counts_only_where_its_the_answer(
    app: Path, words: str, letter: str, *, theirs: bool
) -> None:
    """ "I want a page" holds an "a", and chooses nothing."""
    answer(app, words or "skip")

    assert play_back(app, heard("chat, question 1", letter)) == (0 if theirs else 1)


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (heard("chat", "B"), "A letter alone proves nothing."),
        (heard("chat, question 2", "B"), 'has no "B" from chat, question 2'),
        (heard("chat, question 9", "B"), 'has no "B" from chat, question 9'),
        (heard("voice, question 1", "B"), 'has no "B" from voice, question 1'),
        # It's in the question, and they never said it.
        (heard("chat, question 1", "By phone"), 'has no "By phone"'),
        (heard("chat, question 1", "A page"), 'has no "A page"'),
    ],
)
def test_a_letter_they_didnt_give_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str], source: dict[str, Any], reason: str
) -> None:
    """Any letter is somewhere in a long chat."""
    answer(app, "B", "a cab, by then")
    keep(app, "A page for 10 customers a day")

    assert play_back(app, source) == 1

    assert reason in capsys.readouterr().err
