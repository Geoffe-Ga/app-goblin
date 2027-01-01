"""The questions cover what decides the build, in words anyone can answer."""

import re
from pathlib import Path

import check_recommendation
import pytest
from goblin.interview.answers import TOPICS
from goblin.interview.progress import MOST_QUESTIONS, RECAP_EVERY

from tests.interview.questions import (
    JARGON,
    LONGEST_QUESTION,
    messages_in,
    options_in,
    rows,
    what_is_wrong_with,
)

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview"
GIVE, KEEP, THEIRS = PICKS = ("Give it", "Keep it back", "They know")
NUMBERS = {5: "fifth", 15: "fifteen"}


@pytest.fixture(name="parts")
def read_parts() -> dict[str, str]:
    """Return the page's parts by their headings."""
    text = (SKILL / "references" / "questions.md").read_text(encoding="utf-8")
    parts = (part.partition("\n") for part in text.split("\n## ")[1:])
    return {heading: body for heading, _, body in parts}


@pytest.fixture(name="asked")
def read_questions(parts: dict[str, str]) -> list[str]:
    """Return every question the page would put to a person."""
    tables = ("Find what's still open", "Go a layer down")
    ways = [row[2] for table in tables for row in rows(parts[table])]
    return ways + re.findall(r'^\d\. (".+\?") ', parts["An example"], re.MULTILINE)


@pytest.fixture(name="shown")
def read_messages(parts: dict[str, str]) -> dict[str, str]:
    """Return the example's three messages, by what they do with the pick."""
    return dict(zip(PICKS, messages_in(parts["An example"]), strict=True))


def test_every_topic_has_a_question_and_a_deeper_one(parts: dict[str, str]) -> None:
    """The spec names six things to cover, and the first answer is the easy half."""
    table = rows(parts["Find what's still open"])
    deeper = rows(parts["Go a layer down"])

    assert tuple(row[0] for row in table) == TOPICS
    assert {row[0] for row in deeper} == set(TOPICS)
    assert all(re.fullmatch(r'"[^"?]+\?"', row[2]) for row in table + deeper)
    assert all(row[1] for row in table + deeper)


def test_each_question_says_what_to_do_with_the_pick(parts: dict[str, str]) -> None:
    """Left open, a pick would come with a choice that's hard to undo."""
    table = rows(parts["Find what's still open"]) + rows(parts["Go a layer down"])
    ruled = rows(parts["Recommend, keep it back or leave it out"])

    assert [row[0] for row in ruled] == [*PICKS]
    assert {row[3] for row in table} == {*PICKS}
    assert {row[3] for row in table if row[0] == "What it remembers"} == {KEEP}


def test_the_example_asks_only_what_the_idea_leaves_open(parts: dict[str, str]) -> None:
    """A salon owner isn't asked who a booking page for their salon is for."""
    example = parts["An example"]
    settled = {row[0]: (row[1], row[2]) for row in rows(example)}
    planned = re.findall(r'^\d\. ".+\?" (.+)\.$', example, re.MULTILINE)
    still_open = [topic for topic, (_, ask) in settled.items() if ask == "Yes"]

    assert set(settled) == set(TOPICS)
    assert settled["Who it's for"][1] == "No"
    # A topic is skipped because of their words, and never without any.
    assert all(bool(words) == (ask == "No") for words, ask in settled.values())
    # The kind of app and the layer below add questions of their own.
    assert len(still_open) < len(planned) <= MOST_QUESTIONS
    assert {*planned} == {*PICKS}


def test_each_message_asks_one_thing_and_says_what_it_decides(
    shown: dict[str, str],
) -> None:
    """Two questions at once get one answer, and a bare one gets a quick one."""
    assert {pick: what_is_wrong_with(message) for pick, message in shown.items()} == {
        pick: [] for pick in PICKS
    }


def test_a_pick_comes_with_the_case_against_it(shown: dict[str, str]) -> None:
    """Without it, the easiest answer is yes."""
    assert not [*check_recommendation.find_problems(shown[GIVE])]
    assert len(options_in(shown[GIVE])) > 1


def test_a_pick_thats_kept_back_leaves_no_hint(shown: dict[str, str]) -> None:
    """They'd say yes to it, and nobody would have thought about it."""
    message = shown[KEEP]

    assert "I'm keeping my pick back, because" in message
    assert len(options_in(message)) > 1
    assert not check_recommendation.read_recommendations(message)
    assert not re.search(r"\bI'd (?!say|do)\w+|\brecommend", message)


def test_what_only_they_know_gets_examples_and_no_options(
    shown: dict[str, str],
) -> None:
    """A list to choose from would leave out the true answer."""
    message = shown[THEIRS]

    assert not options_in(message)
    assert not check_recommendation.read_recommendations(message)
    assert "examples, only to start from" in message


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


def test_a_promise_they_already_made_is_looked_for(parts: dict[str, str]) -> None:
    """Their customers would find out first."""
    (rule,) = re.findall(
        r"^\*\*Do they already have customers.*$",
        parts["Find what's still open"],
        re.MULTILINE,
    )
    research = SKILL.parent / "write-spec" / "references" / "research.md"

    assert "that's a question of its own" in rule
    assert "change the app, or tell people before it starts" in rule
    # A search with their name in it goes to another company.
    assert "Don't search for them." in rule
    assert "Open only the pages they've named." in research.read_text(encoding="utf-8")


def test_a_guess_stays_out_of_a_choice_thats_hard_to_undo(
    parts: dict[str, str],
) -> None:
    """The page on recommending says so, and the two would pull apart."""
    ruled = {
        row[0]: row for row in rows(parts["Recommend, keep it back or leave it out"])
    }
    voice = (SKILL / "references" / "voice.md").read_text(encoding="utf-8")

    assert "what it remembers about people" in ruled[KEEP][1]
    assert "](../../../references/teaching.md)" in ruled[GIVE][2]
    assert "Leave the guess out when the choice is hard to undo" in voice


def test_they_hear_the_pick_after_a_hard_choice(parts: dict[str, str]) -> None:
    """Kept back for good, it would be a warning that nobody gave."""
    (rule,) = re.findall(
        r"^- \*\*After a question where you kept it back,\*\*.*$",
        parts["Recommend, keep it back or leave it out"],
        re.MULTILINE,
    )

    assert "say what you'd have done" in rule
    assert "After that it's theirs." in rule


@pytest.mark.parametrize("page", ["SKILL.md", "references/questions.md"])
def test_both_pages_give_the_scripts_limit(page: str) -> None:
    """A skill that disagrees with its own page would be followed at random."""
    text = (SKILL / page).read_text(encoding="utf-8").lower()

    assert "eight to twelve questions" in text
    assert f"{NUMBERS[MOST_QUESTIONS]} is the most" in text
    assert not re.search(r"\bround (?:one|two)\b|\btwo rounds\b", text)


def test_the_page_recaps_when_the_script_says_so(parts: dict[str, str]) -> None:
    """A long list with no end in sight is where people stop."""
    rule = parts["How many, and in which order"]

    assert f"**After every {NUMBERS[RECAP_EVERY]} answer, recap** in a message" in rule
    assert "ask whether they'd like to go on, or stop here" in rule


def test_pushing_back_is_part_of_the_interview(parts: dict[str, str]) -> None:
    """Someone who argues is weighing it, and shouldn't lose their turn for it."""
    rule = parts["When they ask back or push back"]

    assert "None of it counts as a new question, and the question stays open" in rule
    assert "So save nothing in between." in rule
    assert '**"Why?",**' in rule
    assert "never only to be polite" in rule
