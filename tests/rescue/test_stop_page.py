"""Four things end the audit, and each one leads to a person who can help."""

import re
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "rescue-audit"
FOUR = (
    "Health information",
    "Children's information,",
    "Stored card numbers",
    "Signs that someone already got in",
)


@pytest.fixture(name="page")
def read_page() -> str:
    """Return the page about stopping."""
    return (SKILL / "references" / "stop.md").read_text(encoding="utf-8")


def rows(page: str) -> dict[str, list[str]]:
    """Return the table's rows by what the person sees."""
    held = re.findall(r"^\| \*\*(.+?)\*\*(.*) \|$", page, re.MULTILINE)
    return {name: rest.split(" | ")[1:] for name, rest in held}


def test_each_of_the_four_says_who_to_look_for_and_what_to_keep(page: str) -> None:
    """A stop with no next step would leave the person alone with it."""
    found = rows(page)

    assert tuple(found) == FOUR
    for signs, who, keep in found.values():
        assert signs
        assert re.search(r"\b(?:lawyer|expert|assessor)\b", who)
        assert keep


def test_no_card_number_is_copied(page: str) -> None:
    """Keeping proof must not make a second leak."""
    *_, keep = rows(page)["Stored card numbers"]

    assert "No copy of a number, and no picture of one" in keep


def test_stopping_comes_before_anything_else(page: str) -> None:
    """A repair could wipe what an expert needs to see."""
    steps = re.findall(r"^\d\. \*\*(.+?)\*\* ?(.*)$", page, re.MULTILINE)

    assert steps[0][0] == "Stop."
    for word in ("no more checks", "close nothing", "change nothing", "delete nothing"):
        assert word in steps[0][1]
    assert "**Never open the rows to make sure.**" in page
    assert "Nobody wipes or restores anything until the expert has seen it" in page


def test_the_example_ends_on_one_question(page: str) -> None:
    """The person has one thing to answer, and has seen no child's name."""
    said = "\n".join(re.findall(r"^> (.+)$", page, re.MULTILINE))

    assert said.startswith("I've stopped here")
    assert "lawyer who knows children's privacy" in said
    assert said.splitlines()[-1].startswith("Should I ")
    assert said.splitlines()[-1].endswith("?")


@pytest.mark.parametrize(
    ("name", "link", "before"),
    [
        ("SKILL.md", "(references/stop.md)", "## 1. "),
        ("references/leaks.md", "(stop.md)", "## 1. "),
    ],
)
def test_the_rule_stands_before_the_first_step(
    name: str, link: str, before: str
) -> None:
    """It holds from the first answer on."""
    text = (SKILL / name).read_text(encoding="utf-8")

    assert text.index(link) < text.index(before)
