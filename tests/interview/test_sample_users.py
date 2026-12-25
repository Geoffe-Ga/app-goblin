"""Made-up people find holes in the idea, and prove nothing."""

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
# Words that would pass a guess off as something people did.
AS_PROOF = re.compile(
    r"\b(?:evidence|research|tests?|tested|testing|feedback|proves?|validated"
    r"|users (?:said|want|like))\b",
    re.IGNORECASE,
)


@pytest.fixture(name="page")
def read_page() -> str:
    """Return the page about made-up people."""
    return (SKILL / "references" / "sample-users.md").read_text(encoding="utf-8")


@pytest.fixture(name="shown")
def read_shown(page: str) -> str:
    """Return the message that the example would send."""
    example = page.split("\n## An example\n")[1]
    return "\n".join(line for line in example.splitlines() if line.startswith(">"))


def test_the_skill_tries_them_before_round_two() -> None:
    """After it, there'd be no question left to ask."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    first = skill.index("**Ask round one**")
    second = skill.index("**Ask round two**")

    assert first < skill.index("](references/sample-users.md)") < second


def test_three_people_each_find_something(page: str) -> None:
    """Each one wants something, and gets stuck somewhere else."""
    people = rows(page.split("\n## An example\n")[1])
    stuck = [row[2] for row in people]

    assert len(people) == 3
    assert all(all(row) for row in people)
    assert len({*stuck}) == 3


def test_they_have_three_different_needs(page: str) -> None:
    """Three of the same would find one thing between them."""
    needs = page.split("\n## Pick three with different needs\n")[1].split("\n## ")[0]

    assert len(re.findall(r"^\d\. \*\*", needs, re.MULTILINE)) == 3


def test_what_the_person_sees_says_made_up_and_claims_nothing(shown: str) -> None:
    """Someone could spend money on the strength of three invented people."""
    assert shown.startswith("> **Made up:**")
    assert "only my guess" in shown
    assert not AS_PROOF.search(shown)


def test_the_page_forbids_calling_it_evidence(page: str) -> None:
    """The label alone wouldn't stop it further on."""
    assert "never call it evidence, research, testing or feedback" in page
    assert "Don't save the three people in the idea file" in page


def test_the_questions_keep_to_the_limit_and_to_plain_words(shown: str) -> None:
    """They're part of round two, and not a third."""
    asked = re.findall(r'^> \d\. "([^"]+\?)"$', shown, re.MULTILINE)

    assert 1 <= len(asked) <= MOST_IN_A_ROUND
    assert [text for text in asked if JARGON.search(text)] == []
    assert [text for text in asked if len(text.split()) > LONGEST_QUESTION] == []
