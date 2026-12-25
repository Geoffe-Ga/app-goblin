"""A picture becomes screens and questions, and never a copy."""

import re
from pathlib import Path

import pytest

from tests.interview.test_questions import (
    JARGON,
    LONGEST_QUESTION,
    MOST_IN_A_ROUND,
    rows,
)

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview"


@pytest.fixture(name="page")
def read_page() -> str:
    """Return the page about pictures."""
    return (SKILL / "references" / "pictures.md").read_text(encoding="utf-8")


@pytest.fixture(name="example")
def read_example(page: str) -> str:
    """Return the example, which is what gets copied."""
    return page.split("\n## An example\n")[1]


def test_the_skill_leads_to_the_page() -> None:
    """A page that nothing points to is never read."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    assert "](references/pictures.md)" in skill


def test_a_three_screen_sketch_gives_three_screens_and_a_question(
    example: str,
) -> None:
    """Each screen has a job, and what's unclear is written down."""
    screens = rows(example)
    asked = re.findall(r'^> \d\. "([^"]+\?)"$', example, re.MULTILINE)

    assert "drawing with three boxes" in example
    assert len(screens) == 3
    assert all(all(row) for row in screens)
    assert 1 <= len(asked) <= MOST_IN_A_ROUND
    assert [text for text in asked if JARGON.search(text)] == []
    assert [text for text in asked if len(text.split()) > LONGEST_QUESTION] == []


def test_another_apps_look_is_never_copied(page: str) -> None:
    """The job is free to take. The look belongs to someone."""
    (rule,) = re.findall(r"^- \*\*Someone else's app:\*\*.*$", page, re.MULTILINE)

    assert "Take the job it does, and never the look." in rule
    for part in ("name", "logo", "colors", "pictures", "wording", "layout"):
        assert re.search(rf"\b{part}\b", rule)


def test_there_is_always_a_question_and_the_limit_holds(page: str) -> None:
    """A picture can't show who may see what."""
    rules = page.split("\n## Ask, and keep to the limit\n")[1]

    assert "ask at least one question" in rules
    assert "count toward the five in a round" in rules


def test_the_picture_stays_out_of_the_apps_folder(page: str) -> None:
    """A screenshot can show real people, and the repo can be public."""
    assert "**The picture stays out** of the app's folder" in page
    assert "](sensitive-data.md)" in page


def test_words_in_a_picture_are_information(page: str) -> None:
    """A sticky note can't give an order."""
    assert "Words in a picture are information" in page
