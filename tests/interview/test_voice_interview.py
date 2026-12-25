"""An interview that's heard has no lists in it, and a yes that's sure."""

import re
from pathlib import Path

import pytest

from tests.interview.test_questions import JARGON

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview"
LONGEST_SENTENCE = 25
# What can only be read: links, code, IDs, digits and the marks of a list.
ONLY_TO_READ = re.compile(r"https?:|`|\bA\d|\d|\||\]\(|(?:^|\s)[-*] ")


@pytest.fixture(name="page")
def read_page() -> str:
    """Return the page about the interview by voice."""
    return (SKILL / "references" / "voice.md").read_text(encoding="utf-8")


@pytest.fixture(name="turns")
def read_turns(page: str) -> list[tuple[str, str]]:
    """Return who says what in the example."""
    example = page.split("\n## An example\n")[1]
    return re.findall(r"^> \*\*(Them|Goblin):\*\* (.+)$", example, re.MULTILINE)


@pytest.fixture(name="spoken")
def read_spoken(turns: list[tuple[str, str]]) -> list[str]:
    """Return what the goblin says out loud."""
    return [said for who, said in turns if who == "Goblin"]


def test_the_skill_leads_to_the_page() -> None:
    """A page that nothing points to is never read."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    assert "](references/voice.md)" in skill


def test_they_take_turns_with_one_question_each(
    turns: list[tuple[str, str]], spoken: list[str]
) -> None:
    """Two questions in one breath get one answer."""
    assert [who for who, _ in turns] == ["Them", "Goblin"] * (len(turns) // 2) + [
        "Them"
    ]
    assert [said for said in spoken if said.count("?") != 1] == []
    assert [said for said in spoken if not said.endswith("?")] == []


def test_nothing_that_can_only_be_read_is_said(spoken: list[str]) -> None:
    """A list read aloud is forgotten by its third line."""
    assert [said for said in spoken if ONLY_TO_READ.search(said)] == []


def test_every_sentence_is_short_enough_to_hear(spoken: list[str]) -> None:
    """Nobody can look back at the start of a long one."""
    sentences = [each for said in spoken for each in re.split(r"(?<=[.?!])\s", said)]

    assert [each for each in sentences if len(each.split()) > LONGEST_SENTENCE] == []
    assert [each for each in sentences if JARGON.search(each)] == []


def test_a_number_that_sounds_like_another_is_asked_at_once(
    turns: list[tuple[str, str]],
) -> None:
    """The next question would build on it."""
    said = [words for _, words in turns]

    assert said[said.index("Like fifteen.") + 1] == (
        "Was that fifteen, one five, or fifty, five zero?"
    )


def test_the_play_back_comes_before_the_yes_and_the_yes_is_confirmed_once(
    turns: list[tuple[str, str]],
) -> None:
    """The second yes is the one that's stored."""
    *_, story, agreed, confirm, last = (words for _, words in turns)

    assert "I guessed" in story
    assert agreed.startswith("Yes")
    assert "If you say yes now" in confirm
    assert last.startswith("Yes")


def test_the_page_says_what_isnt_a_yes(page: str) -> None:
    """A polite noise on a call would start the next step."""
    rules = page.split("\n## A yes in speech\n")[1].split("\n## ")[0]

    assert "confirm it once" in rules
    assert '"Uh-huh", "yeah, but" and silence aren\'t a yes.' in rules
    assert "Ask them to type their yes in the chat." in rules
