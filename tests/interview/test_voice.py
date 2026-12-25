"""What was said is kept, and what may have been misheard is asked."""

import re
import shlex
from pathlib import Path

import interview
import pytest
from goblin.interview.voice import TEENS, TENS, listen

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview" / "SKILL.md"
SAID = (
    "um so I want a a booking page, uh, we get about fifteen customers a day "
    "and Marlow does the the colour. There are 3 chairs."
)


def hear(folder: Path, transcript: str) -> int:
    """Run the command on a transcript."""
    path = folder / "words.txt"
    path.write_text(transcript, encoding="utf-8")
    return interview.main(["voice", "--file", str(path)])


def test_a_spoken_idea_is_tidied_and_its_doubts_are_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The whole answer, as Claude reads it."""
    assert hear(tmp_path, SAID) == 0

    assert capsys.readouterr().out == (
        "Tidied, to work from:\n"
        "\n"
        "So I want a booking page, we get about [fifteen or fifty?] customers a day "
        "and Marlow does the colour. There are 3 chairs.\n"
        "\n"
        "Check with the person:\n"
        "\n"
        '- Ask, and don\'t guess: "page, we get about ... customers a day and" '
        "Fifteen or fifty?\n"
        "- Say these numbers back: 3\n"
        "- Check how these names are spelled: Marlow\n"
    )
    assert (tmp_path / "words.txt").read_text(encoding="utf-8") == SAID


@pytest.mark.parametrize(
    ("said", "either"),
    [
        *(
            (word, f"{teen} or {ten}")
            for teen, ten in zip(TEENS, TENS, strict=True)
            for word in (teen, ten)
        ),
        *((str(number), "15 or 50") for number in (15, 50)),
        ("13", "13 or 30"),
        ("90", "19 or 90"),
        ("$15", "$15 or $50"),
        ("50%", "15% or 50%"),
        ("3:15", "3:15 or 3:50"),
        ("13:30", "13:13 or 13:30"),
        ("15:15", "15:15 or 15:50"),
        ("Fifty", "fifteen or fifty"),
    ],
)
def test_a_number_that_sounds_like_another_is_never_settled(
    said: str, either: str
) -> None:
    """Whichever one the software wrote, the other is as likely."""
    heard = listen(f"we need {said} of them")

    assert heard.tidy == f"We need [{either}?] of them"
    assert len(heard.doubts) == 1
    assert heard.doubts[0].lower().endswith(f"{either}?")
    assert heard.numbers == ()


@pytest.mark.parametrize("said", ["12", "1,500", "2015", "$150", "twenty", "4.5"])
def test_any_other_number_is_said_back_once(said: str) -> None:
    """It sounds like nothing else, so hearing it is enough."""
    heard = listen(f"about {said} now and {said} later")

    assert heard.doubts == ()
    assert heard.numbers == (said,)
    assert said in heard.tidy


@pytest.mark.parametrize(
    "said",
    [
        "No no, never show that",
        "It's very very important",
        "It works so so",
        "Uh-huh, that's right",
        "Uh huh, that's right",
        "She works in the ER now",
        "It's 30 mm wide, he had had enough",
        "I like the umbrella and the hammer",
        "",
    ],
)
def test_nothing_that_carries_a_meaning_is_dropped(said: str) -> None:
    """Yes, no and a second "very" are words, and not noise."""
    heard = listen(f"{said}. The end.")

    assert re.sub(r"\[.*?\]", "30", heard.tidy) == f"{said}. The end."


@pytest.mark.parametrize(
    ("said", "tidy"),
    [
        ("Er, the page", "The page"),
        ("it's, um, a page", "It's, a page"),
        ("we need, we need it to to work, ummm", "We need, we need it to work,"),
        ("the, the salon", "The salon"),
        ("I\u2019m hmm\nready", "I'm ready"),
    ],
)
def test_sounds_and_stutters_go(said: str, tidy: str) -> None:
    """They make a transcript hard to read, and say nothing."""
    assert listen(said).tidy == tidy


def test_a_code_isnt_a_number_to_check() -> None:
    """Nobody says "B fifteen" and means a count."""
    heard = listen("we use form B15 and room A7")

    assert heard.doubts == heard.numbers == ()
    assert heard.tidy == "We use form B15 and room A7"


def test_names_are_found_in_the_middle_of_a_sentence() -> None:
    """A capital that starts a sentence says nothing about the word."""
    heard = listen(
        "Hello. Then Dave Smith and Ana come on Tuesday, and I'm there. Who? Bob, Ana."
    )

    # Nobody can tell whether Bob is a name or only the first word.
    assert heard.names == ("Dave Smith", "Ana")


def test_a_clean_transcript_has_nothing_to_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty list would look like a check that failed."""
    assert hear(tmp_path, "just a page for my plants") == 0

    assert capsys.readouterr().out == (
        "Tidied, to work from:\n\nJust a page for my plants\n"
    )


def test_an_empty_transcript_is_said_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The recording may have failed."""
    assert hear(tmp_path, " \n") == 1

    assert capsys.readouterr().err == (
        "The transcript is empty. Ask them to say it again.\n"
    )


def test_the_skill_names_the_command_and_leaves_the_choice_to_them() -> None:
    """A renamed option would send Claude back to guessing."""
    text = SKILL.read_text(encoding="utf-8")
    (command,) = re.findall(r"interview\.py\" (voice .*)", text)

    assert interview.build_parser().parse_args(shlex.split(command)).command == "voice"
    assert "`[fifteen or fifty?]`" in text
    assert "never pick one, not even in the summary" in text
