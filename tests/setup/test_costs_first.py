"""What it costs and what's public come before anything that's hard to take back."""

import re
from pathlib import Path

import cost_note
import pytest

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "first-time-setup"


@pytest.fixture(name="skill")
def read_skill() -> str:
    """Return the skill's own page."""
    return (SKILL / "SKILL.md").read_text(encoding="utf-8")


@pytest.fixture(name="page")
def read_page() -> str:
    """Return the page with both notes."""
    return (SKILL / "references" / "costs.md").read_text(encoding="utf-8")


def test_both_notes_come_before_the_first_step(skill: str) -> None:
    """The first thing the skill does is show them."""
    [first, second, *_] = re.split(r"^## ", skill, flags=re.MULTILINE)[1:]

    assert first.startswith("Before step one\n")
    assert "(references/costs.md)" in first
    assert "and wait" in first
    assert second.startswith("Find the step\n")


def test_the_repo_waits_for_both_notes(skill: str) -> None:
    """Somebody can arrive in the middle, so it's asked again where it counts."""
    [_, stop] = skill.split("## Ask before you make the repo\n")

    assert stop.index("Before step one") < stop.index("make the repo if you can here")


def test_every_price_comes_from_the_page_that_dates_it(skill: str, page: str) -> None:
    """A price written twice goes stale in one of the places."""
    notes = cost_note.read_notes(cost_note.COSTS.read_text(encoding="utf-8"))

    assert [step for step in notes if f'cost_note.py" show {step}\n' not in page] == []
    assert "the day it was read" in page
    prices = re.compile(r"\$\d")
    assert not prices.search(skill + page)


@pytest.mark.parametrize(
    "shown",
    ["all the code", "every earlier version", "planning files", "the interview"],
)
def test_a_public_repo_hides_nothing(page: str, shown: str) -> None:
    """Each of these is easy to forget until it is too late."""
    [public] = re.findall(r"^- \*\*Public:\*\* (.+)$", page, re.MULTILINE)

    assert "anyone can read" in public
    assert shown in public


def test_a_free_private_repo_says_what_it_lacks(page: str) -> None:
    """Private isn't simply the safe answer."""
    [private] = re.findall(r"^- \*\*Private:\*\* (.+)$", page, re.MULTILINE)

    assert "no protected branches and no automatic merging" in private


def test_no_repo_is_made_before_the_scope_has_a_yes(skill: str) -> None:
    """A repo for an app nobody agreed to is the first thing to throw away."""
    [_, stop] = skill.split("## Ask before you make the repo\n")

    check = stop.index('spec.py" ready --folder')
    assert check < stop.index("make no repo") < stop.index("make the repo if you can")
