"""Each kind of app gets its own few questions, and the limits stay the same."""

import re
from pathlib import Path

import pytest
from goblin.interview.answers import TOPICS
from goblin.interview.progress import MOST_QUESTIONS

from tests.interview.questions import JARGON, LONGEST_QUESTION, PICKS, rows

REFERENCES = (
    Path(__file__).parents[2] / "plugin" / "skills" / "interview" / "references"
)
KINDS = (
    "shop",
    "booking",
    "community",
    "internal-tool",
    "content",
    "game",
    "assistant",
)
# A second question that hangs on to the first one.
SECOND_QUESTION = re.compile(
    r",? and (?:who|what|how|when|where|which|is|are|does|do|could|should) [^,]*\?",
)
# The names that the page on sensitive data gives its four kinds.
SENSITIVE_KINDS = ("health", "children", "money", "identity")


def read(name: str) -> str:
    """Return one of the skill's pages."""
    return (REFERENCES / name).read_text(encoding="utf-8")


def part(page: str, heading: str) -> str:
    """Return what's under a heading, without the parts after it."""
    return page.split(f"\n## {heading}\n")[1].split("\n## ")[0]


def questions(kind: str) -> list[list[str]]:
    """Return a kind's questions: topic, question, what it decides and the pick."""
    return rows(part(read(f"kinds/{kind}.md"), "Ask"))


def test_every_kind_can_be_found_from_the_questions() -> None:
    """A page that nothing points to is never read."""
    table = rows(part(read("questions.md"), "Pick the kind of app"))
    named = [re.findall(r"\]\((kinds/[\w-]+\.md)\)", row[0]) for row in table]
    pages = {path.name for path in (REFERENCES / "kinds").iterdir()}

    assert named == [[f"kinds/{kind}.md"] for kind in KINDS]
    assert all(signs for _, signs in table)
    assert pages == {f"{kind}.md" for kind in KINDS}


@pytest.mark.parametrize("kind", KINDS)
def test_a_kind_leaves_room_for_the_other_topics(kind: str) -> None:
    """A long list would use up the questions that every app needs."""
    table = questions(kind)

    assert 3 <= len(table) <= MOST_QUESTIONS - len(TOPICS)
    assert {topic for topic, *_ in table} <= {*TOPICS}
    assert all(decides for _, _, decides, _ in table)


@pytest.mark.parametrize("kind", KINDS)
def test_a_kinds_questions_are_in_plain_words(kind: str) -> None:
    """Nobody should have to look a word up, or read a question twice."""
    asked = [question for _, question, *_ in questions(kind)]

    assert all(re.fullmatch(r'"[^"?]+\?"', text) for text in asked)
    assert [text for text in asked if JARGON.search(text)] == []
    assert [text for text in asked if len(text.split()) > LONGEST_QUESTION] == []


@pytest.mark.parametrize("kind", KINDS)
def test_each_question_asks_one_thing(kind: str) -> None:
    """Two in one sentence get one answer, and the other half gets lost."""
    asked = [question for _, question, *_ in questions(kind)]

    assert [text for text in asked if SECOND_QUESTION.search(text)] == []


@pytest.mark.parametrize("kind", KINDS)
def test_each_question_says_what_to_do_with_the_pick(kind: str) -> None:
    """Without it, a pick could come with a choice that's hard to undo."""
    picks = {pick for *_, pick in questions(kind)}

    assert picks <= {*PICKS}
    assert {"Give it", "They know"} <= picks


def test_who_gets_in_and_who_sees_what_come_without_a_pick() -> None:
    """Everyone who has joined would have to start again."""
    access = re.compile(r"who gets in|guards|a stranger|a sign-in|same screens")
    picks = {
        decides: pick
        for kind in KINDS
        for _, _, decides, pick in questions(kind)
        if access.search(decides)
    }

    assert len(picks) >= len(KINDS)
    # Who it is can be a fact about their life. It's never the goblin's to suggest.
    assert "Give it" not in picks.values()


def test_a_shop_is_asked_about_refunds_and_a_game_isnt() -> None:
    """The kind has to change what gets asked."""
    refund = re.compile(r"\brefund|\bmoney back\b", re.IGNORECASE)
    asked = {
        kind: any(refund.search(question) for _, question, *_ in questions(kind))
        for kind in KINDS
    }

    assert asked == dict.fromkeys(KINDS, False) | {"shop": True}


def test_someone_is_asked_who_pays_for_the_ai() -> None:
    """A bill that grows with every use is a bad surprise."""
    rules = part(read("questions.md"), "Pick the kind of app")
    (row,) = (row for row in questions("assistant") if "bill" in row[2])

    assert "**Does it use AI, whatever its kind?** Ask who pays for that" in rules
    # An answer about cost would be lost among the ones about people.
    assert row[0] == "Where it runs"


def test_no_question_belongs_to_two_kinds() -> None:
    """One that suits every kind belongs on the page they share."""
    asked = [question for kind in KINDS for _, question, *_ in questions(kind)]

    assert len(asked) == len({*asked})


@pytest.mark.parametrize("kind", KINDS)
def test_a_kind_says_what_to_leave_alone_and_what_to_watch(kind: str) -> None:
    """Each question left out is one more for something that matters."""
    page = read(f"kinds/{kind}.md")
    watch = part(page, "Watch for")

    assert re.search(r"^- ", part(page, "Leave out"), re.MULTILINE)
    assert "](../sensitive-data.md)" in watch
    assert any(f"**{name}**" in watch.lower() for name in SENSITIVE_KINDS)


def test_the_kind_keeps_to_one_at_a_time_and_to_the_limit() -> None:
    """The limit is what keeps the interview short enough to finish."""
    rules = part(read("questions.md"), "Pick the kind of app")

    assert "**One thing at a time holds here too.**" in rules
    assert "**The limit stays the same, whatever the kind.**" in rules


def test_the_example_takes_a_question_from_the_salons_kind() -> None:
    """The example is what gets copied, so it shows the page in use."""
    example = part(read("questions.md"), "An example")

    assert "](kinds/booking.md)" in example
