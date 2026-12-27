"""The page on recommending asks first where a wrong turn would cost the most."""

import re
from pathlib import Path

import pytest
from goblin.state.steps import Found, name_the_step

PAGE = Path(__file__).parents[2] / "plugin" / "references" / "teaching.md"
QUESTION = "Which way are you leaning, and why?"


@pytest.fixture(name="parts")
def read_parts() -> dict[str, str]:
    """Return the page's parts by their headings, in order."""
    text = PAGE.read_text(encoding="utf-8")
    parts = (part.partition("\n") for part in text.split("\n## ")[1:])
    return {heading: body for heading, _, body in parts}


@pytest.fixture(name="asking")
def read_asking(parts: dict[str, str]) -> str:
    """Return the part about choices that are hard to undo."""
    return parts["When it's hard to undo, ask first"]


@pytest.mark.parametrize(
    ("choice", "ask"),
    [
        ("Which database holds the bookings", "Yes"),
        ("How people sign in", "Yes"),
        ("The color of a button", "No"),
    ],
)
def test_only_a_choice_thats_hard_to_undo_asks(
    asking: str, choice: str, ask: str
) -> None:
    """A question about every button would teach people to skip them all."""
    rows = [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in asking.splitlines()
        if line.startswith("|")
    ]
    answers = {row[0]: row[1] for row in rows}

    assert answers[choice] == ask


def test_the_question_comes_before_the_pick(parts: dict[str, str], asking: str) -> None:
    """Once they've seen a pick, their answer is about that pick."""
    order = [*parts]

    assert order.index("When it's hard to undo, ask first") < order.index(
        "The four parts"
    )
    assert "Before you name your pick, and with no hint of it" in asking


def test_the_decide_step_leads_to_the_question() -> None:
    """The sheet shows a pick on every card, so after it the question is too late."""
    start = PAGE.parents[1] / "skills" / "start" / "SKILL.md"
    (line,) = re.findall(
        r"^- \*\*`skill` is `decide`.*$",
        start.read_text(encoding="utf-8"),
        re.MULTILINE,
    )

    assert "first ask which way they lean" in line
    assert "(../../references/teaching.md)" in line
    assert 'At "Just build", skip that.' in line
    decide = name_the_step(Found(frozenset({"IDEA.md"}), interview_done=True))
    assert decide.next.startswith("Ask which way they lean on each choice")


def test_the_question_says_it_can_be_skipped(asking: str) -> None:
    """Someone who doesn't know they can skip it feels tested."""
    (asked,) = re.findall(r"^> (.*)$", asking, re.MULTILINE)

    assert asked.startswith(QUESTION)
    assert "skip" in asked.removeprefix(QUESTION)


def test_a_full_stop_drops_the_idea_and_never_a_warning(parts: dict[str, str]) -> None:
    """Someone would say yes to something they couldn't see."""
    full = parts["When a stop has too much to say"]
    order = re.findall(r"^\d\. \*\*(.*?)\*\*", full, re.MULTILINE)

    assert order[0] == "What their yes would allow, and any warning."
    assert order[-1] == "The question,"
    assert "These stay whole" in full
    assert "first the idea" in full
    assert "Never shorten a warning to make room" in full
    assert "**It's the first thing to go**" in parts["One idea at each stop"]


def test_skipping_works_the_first_time(asking: str) -> None:
    """Asking twice is a way of not taking the answer."""
    (rule,) = re.findall(r"^- \*\*They skip it:\*\* (.*)$", asking, re.MULTILINE)

    assert '"skip"' in rule
    assert "Take it the first time" in rule
    assert "don't ask about that choice again" in rule
    assert "It isn't a yes to your pick" in rule


def test_a_sheets_pick_needs_a_case_against_that_nothing_checks(
    parts: dict[str, str],
) -> None:
    """The builder takes a pick with no `cons`, so the goblin has to look."""
    rule = parts["Check it before you send it"]

    assert "Give it at least one, because the sheet's builder doesn't check" in rule


def test_a_no_to_the_pick_is_no_yes_to_the_rest(parts: dict[str, str]) -> None:
    """A deletion shown beside the pick would otherwise slip through."""
    rule = parts["When they choose something else"]

    assert "isn't a yes to the rest of what you showed" in rule
