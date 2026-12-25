"""Sensitive data is noticed early, and nobody is told that an app is safe."""

import re
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview"
KINDS = ["Health", "Children", "Money", "Identity"]


@pytest.fixture(name="page")
def read_page() -> str:
    """Return the page about sensitive data."""
    return (SKILL / "references" / "sensitive-data.md").read_text(encoding="utf-8")


@pytest.fixture(name="skill")
def read_skill() -> str:
    """Return the skill that leads to it."""
    return (SKILL / "SKILL.md").read_text(encoding="utf-8")


def tables(text: str) -> list[list[list[str]]]:
    """Return the cells of every table, without the headings."""
    found = re.findall(r"(?:^\|.*\n)+", text, re.MULTILINE)
    return [
        [
            [cell.strip() for cell in line.split("|")[1:-1]]
            for line in table.splitlines()
        ]
        for table in (found_one.split("\n", 2)[2] for found_one in found)
    ]


def test_every_kind_has_signs_and_someone_to_talk_to(page: str) -> None:
    """A kind in only one of the tables would be noticed and lead nowhere."""
    signs, advice = tables(page)

    assert [row[0] for row in signs] == KINDS
    assert [row[0] for row in advice] == KINDS
    assert all(all(row) for row in signs + advice)
    assert all(re.search("lawyer|accountant", row[1]) for row in advice)


def test_the_example_names_both_kinds_and_the_advice_first(page: str) -> None:
    """The person hears what it means before they're asked anything."""
    _, example = page.split("## An example\n")
    said, answer = example.split("\n\n> ", 1)
    before_the_choice = answer.partition("Do you want")[0]

    assert "Kids sign in to track asthma" in said
    assert "**children's**" in before_the_choice
    assert "**health**" in before_the_choice
    assert "talk to a lawyer" in before_the_choice
    assert "before we design anything" in before_the_choice


def test_the_skill_looks_before_it_asks_anything(skill: str) -> None:
    """Noticing it after the questions would be too late."""
    looks = skill.index("](references/sensitive-data.md)")

    assert looks < skill.index("## 2. Ask about it")
    for kind in ("health", "children", "money", "proof of who someone is"):
        assert kind in skill[looks : skill.index("## 2. Ask about it")]


def test_the_choice_reaches_the_next_step(skill: str) -> None:
    """The next step reads the play-back, so it has to be in there."""
    assert "sensitive data" in skill[skill.index("## 3. Play it back") :]


def test_the_example_promises_nothing(page: str) -> None:
    """Nobody checked, so nobody can say it."""
    example = page.split("## An example\n")[1].lower()

    assert not re.search(r"\b(?:safe|secure|legal|compliant)\b", example)
    assert "Never call the app safe, legal or compliant." in page
