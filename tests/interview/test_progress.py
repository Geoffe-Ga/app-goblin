"""An interview that was broken off carries on from what the file holds."""

from pathlib import Path

import interview
import pytest
from goblin.interview.progress import (
    ALL_ANSWERED,
    MOST_QUESTIONS,
    NO_MORE,
    PENDING,
    RECAP,
    RECAP_EVERY,
    count_answered,
    say_what_comes_next,
)

from tests.interview.test_idea import idea_in, keep, make_app, write

__all__ = ["make_app"]

QUESTION = b"Question 1 of about 8.\n\n**How long can someone keep a tool?**\n"
PART = "\n**App Goblin asked:**\n\n> How long?\n\n**In their words:**\n\n> a week\n"


def answer(app: Path, times: int, words: str = "a week") -> None:
    """Save as many answers, each with its question."""
    asked = write(app.parent, "question.txt", QUESTION)
    for _ in range(times):
        assert keep(app, words, asked=asked) == 0


def test_each_saved_answer_names_the_next_question(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The number in the next message comes from the file."""
    answer(app, 1)

    assert capsys.readouterr().out == (
        f"Added to {idea_in(app)}\n"
        "Answered so far: 1. Next is question 2, and 14 is the most you can still "
        "ask.\n"
    )


def test_another_chat_finds_the_same_place(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody has to remember which question was the last."""
    keep(app)
    answer(app, 3, "skip")
    told = capsys.readouterr().out.splitlines()[-1]

    assert interview.main(["question", "--folder", str(app)]) == 0

    assert capsys.readouterr().out == f"{told}\n"
    assert told.startswith("Answered so far: 3. Next is question 4")


def test_before_the_first_answer_the_first_question_is_next(app: Path) -> None:
    """Their idea alone answers nothing that was asked."""
    keep(app)

    said = say_what_comes_next(idea_in(app).read_text(encoding="utf-8"))

    assert said.startswith("Answered so far: 0. Next is question 1,")
    assert RECAP not in said


@pytest.mark.parametrize("answered", range(1, MOST_QUESTIONS))
def test_a_recap_is_due_after_every_fifth(answered: int) -> None:
    """Often enough to correct something, and seldom enough to read."""
    said = say_what_comes_next(PART * answered)

    assert said.endswith(RECAP) == (answered % RECAP_EVERY == 0)
    assert ("it's the last one" in said) == (answered == MOST_QUESTIONS - 1)


@pytest.mark.parametrize("answered", [MOST_QUESTIONS, MOST_QUESTIONS + 2])
def test_after_the_most_nothing_is_asked(answered: int) -> None:
    """The limit holds in a new chat too."""
    said = say_what_comes_next(PART * answered)

    assert said == f"Answered so far: {answered}. {NO_MORE}"


@pytest.mark.parametrize("more", ["", ", waiting for a yes"])
def test_answers_that_were_played_back_arent_asked_again(more: str) -> None:
    """They only wait for a yes, or they have one."""
    idea = f"{PART}\n## Interview answers{more}\n\n- **A1. Who it's for:** Me.\n"

    assert say_what_comes_next(idea) == ALL_ANSWERED


def test_their_own_words_dont_count_as_a_question(app: Path) -> None:
    """Someone can paste a part of an older file."""
    keep(app, "**App Goblin asked:**\n\nhow long?")

    assert count_answered(idea_in(app).read_text(encoding="utf-8")) == 0


def test_no_idea_yet_says_so(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Zero answers would send the first question to nobody's app."""
    assert interview.main(["question", "--folder", str(app)]) == 1

    assert "There's no idea in" in capsys.readouterr().err


def send(app: Path, question: bytes = QUESTION) -> int:
    """Keep a question that's about to go out."""
    sent = write(app.parent, "question.txt", question)
    return interview.main(["question", "--folder", str(app), "--send", str(sent)])


def test_a_question_that_was_broken_off_comes_back_whole(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A new chat would ask something else, and the first one would be lost."""
    keep(app)
    answer(app, 2)
    capsys.readouterr()

    assert send(app) == 0
    assert capsys.readouterr().out.startswith("Question 3 is kept until")
    assert interview.main(["question", "--folder", str(app)]) == 0

    said = capsys.readouterr().out
    assert said.startswith("Question 3 went out and has no answer yet.")
    assert str(idea_in(app).with_name(PENDING)) in said
    assert said.endswith(
        "\n\nQuestion 1 of about 8.\n\n" + "**How long can someone " "keep a tool?**\n"
    )


def test_an_answer_settles_the_question_that_waited(app: Path) -> None:
    """It would be asked again in the next chat."""
    keep(app)
    send(app)
    waiting = idea_in(app).with_name(PENDING)

    # More about the idea isn't an answer, and the question still stands.
    assert keep(app, "oh and it has to be free") == 0
    assert waiting.is_file()
    assert keep(app, "a week", asked=waiting) == 0

    assert not waiting.exists()
    assert "> **How long can someone keep a tool?**" in idea_in(app).read_text("utf-8")


def test_a_newer_question_takes_the_place_of_the_one_before(app: Path) -> None:
    """Only one is ever open."""
    keep(app)
    send(app)

    assert send(app, b"Who can add one?") == 0

    assert idea_in(app).with_name(PENDING).read_bytes() == b"Who can add one?"


def test_an_empty_question_keeps_the_one_that_waits(app: Path) -> None:
    """A failed write would wipe it out."""
    keep(app)
    send(app)

    assert send(app, b" \n") == 1

    assert idea_in(app).with_name(PENDING).read_bytes() == QUESTION
