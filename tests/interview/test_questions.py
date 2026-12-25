"""The questions cover what decides the build, in words anyone can answer."""

import re
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview"
TOPICS = [
    "Who it's for",
    "What it must do first",
    "What it must never do",
    "What it remembers",
    "Where it runs",
    "What done looks like",
]
MOST_IN_A_ROUND = 5
LONGEST_QUESTION = 30
# Words that a person who doesn't code would have to look up.
JARGON = re.compile(
    r"\b(?:admins?|api|auth\w*|back[- ]?end|crud|data(?:base)?|deploy\w*|endpoints?"
    r"|entit\w+|features?|front[- ]?end|host(?:ed|ing)|mvp|native|permissions?"
    r"|personas?|platforms?|requirements?|responsive|roles?|scal(?:e|able)|schemas?"
    r"|scope|stack|stakeholders?|storage|use[- ]cases?|users?|workflows?)\b",
    re.IGNORECASE,
)


def rows(part: str) -> list[list[str]]:
    """Return the cells of a table, without its heading."""
    lines = [line for line in part.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.split("|")[1:-1]] for line in lines[2:]]


@pytest.fixture(name="parts")
def read_parts() -> dict[str, str]:
    """Return the page's parts by their headings."""
    text = (SKILL / "references" / "questions.md").read_text(encoding="utf-8")
    parts = (part.partition("\n") for part in text.split("\n## ")[1:])
    return {heading: body for heading, _, body in parts}


@pytest.fixture(name="asked")
def read_questions(parts: dict[str, str]) -> list[str]:
    """Return every question the page would put to a person."""
    ways = [row[2] for row in rows(parts["Find what's still open"])]
    return ways + re.findall(
        r'(?:^\d\. |is one question: )(".*")$', parts["An example"], re.MULTILINE
    )


def test_every_topic_has_a_question(parts: dict[str, str]) -> None:
    """The spec names six things to cover."""
    table = rows(parts["Find what's still open"])

    assert [row[0] for row in table] == TOPICS
    assert all(re.fullmatch(r'".+\?"', row[2]) for row in table)


def test_the_example_asks_only_what_the_idea_leaves_open(parts: dict[str, str]) -> None:
    """A salon owner isn't asked who a booking page for their salon is for."""
    example = parts["An example"]
    settled = {row[0]: (row[1], row[2]) for row in rows(example)}
    first_round = re.findall(r"^\d\. ", example, re.MULTILINE)
    still_open = [topic for topic, (_, ask) in settled.items() if ask == "Yes"]

    assert set(settled) == set(TOPICS)
    assert settled["Who it's for"][1] == "No"
    # A topic is skipped because of their words, and never without any.
    assert all(bool(words) == (ask == "No") for words, ask in settled.values())
    assert len(first_round) == len(still_open) <= MOST_IN_A_ROUND


def test_the_words_that_settle_a_topic_are_theirs(parts: dict[str, str]) -> None:
    """A topic the goblin only guessed at would be skipped too."""
    example = parts["An example"]
    (said,) = re.findall(r'^They said: "(.+)"$', example, re.MULTILINE)
    quoted = [re.findall(r'"([^"]+)"', row[1]) for row in rows(example) if row[1]]

    assert quoted
    assert all(words and words[0] in said.lower() for words in quoted)


def test_every_question_is_in_plain_words(asked: list[str]) -> None:
    """Nobody should have to look a word up, or read a question twice."""
    assert len(asked) > len(TOPICS)
    assert [text for text in asked if JARGON.search(text)] == []
    assert [text for text in asked if len(text.split()) > LONGEST_QUESTION] == []


@pytest.mark.parametrize("page", ["SKILL.md", "references/questions.md"])
def test_both_pages_give_the_same_limits(page: str) -> None:
    """A skill that disagrees with its own page would be followed at random."""
    text = (SKILL / page).read_text(encoding="utf-8").lower()

    assert "two rounds" in text
    assert "five" in text
    assert "round three" not in text
