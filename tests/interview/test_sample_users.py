"""Made-up people find holes in the idea, and prove nothing."""

import re
from pathlib import Path

import pytest

from tests.interview.questions import messages_in, rows, what_is_wrong_with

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


def test_the_skill_tries_them_once_the_topics_are_settled() -> None:
    """Before that they'd find what's open anyway, and after it, nothing is asked."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    step = skill.index("](references/sample-users.md)")

    assert skill.index("**Ask the first question,**") < step
    assert step < skill.index("\n## 3. Play it back\n")
    assert "once the six topics are settled" in skill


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
    assert "> **Made up:**" in shown
    assert "only my guess" in shown
    assert not AS_PROOF.search(shown)


def test_the_page_forbids_calling_it_evidence(page: str) -> None:
    """The label alone wouldn't stop it further on."""
    assert "never call it evidence, research, testing or feedback" in page
    assert "Don't save the three people in the idea file" in page


def test_what_they_led_to_is_one_question_like_any_other(page: str) -> None:
    """Three holes at once would be three questions at once."""
    (message,) = messages_in(page.split("\n## An example\n")[1])

    assert not what_is_wrong_with(message)
