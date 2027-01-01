"""What's said about another product can be checked."""

import re
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview"
LINK = re.compile(r"\[[^\]]+\]\((https://[^)\s]+)\)")


@pytest.fixture(name="page")
def read_page() -> str:
    """Return the page about similar products."""
    return (SKILL / "references" / "competitors.md").read_text(encoding="utf-8")


@pytest.fixture(name="shown")
def read_shown(page: str) -> str:
    """Return the message that the example would send."""
    example = page.split("\n## An example\n")[1]
    return "\n".join(line for line in example.splitlines() if line.startswith(">"))


def test_the_skill_looks_as_early_as_it_can() -> None:
    """Nobody should answer ten questions about something they can have today."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    asking = skill.split("\n## 2. Ask about it\n")[1].split("\n## 3.")[0]

    assert "before the first question if you can" in asking
    assert "](references/competitors.md)" in asking


def test_every_product_has_a_link_and_the_message_has_a_date(shown: str) -> None:
    """Prices change, so a claim without a day is worth little."""
    products = [line for line in shown.splitlines() if line.startswith("> - ")]

    assert 2 <= len(products) <= 4
    assert all(LINK.search(product) for product in products)
    assert re.search(r"\b[A-Z][a-z]+ \d{1,2}\b", shown)


def test_the_examples_products_are_invented(page: str) -> None:
    """A real one would be an old claim that nobody opened again."""
    assert all(
        address.split("/")[2].endswith(".example") for address in LINK.findall(page)
    )
    assert "The names and links here are invented." in page


def test_a_claim_needs_a_page_that_was_opened(page: str) -> None:
    """A search result is written to be clicked, and memory gets old."""
    assert "open the product's own page before you say anything about it" in page
    assert "**No link, no claim.**" in page


def test_an_old_copy_keeps_its_own_date(page: str) -> None:
    """Today's date on an old price would make it look new."""
    (row,) = re.findall(r"^\| Day you read it \|.*$", page, re.MULTILINE)
    (rule,) = re.findall(r"^- \*\*A stored copy can be.*$", page, re.MULTILINE)

    assert "the day that the copy is from" in row
    assert "Give that date" in rule


def test_nothing_found_says_where_it_looked(page: str) -> None:
    """Not finding anything is different from there being nothing."""
    rule = page.split("\n## Nothing found\n")[1].split("\n## ")[0]

    assert "with where you looked" in rule
    assert "Never say that nothing like it exists." in rule


def test_it_says_what_doing_the_whole_job_takes(page: str) -> None:
    """Too strict a reading hides a good product, and a loose one ends every idea."""
    rule = page.split("\n## What does the whole job\n")[1].split("\n## ")[0]

    assert "all of this is on a page you opened" in rule
    assert "what this app must do first" in rule
    assert "They could start today" in rule
    assert "what they said the app must never do" in rule


def test_a_claim_nobody_can_check_is_said_as_one(page: str) -> None:
    """Many tiny products say they do it, and trying one takes minutes."""
    (rule,) = re.findall(r"^\*\*Several small ones may only.*$", page, re.MULTILINE)

    assert "Name two at most" in rule
    assert "Say what you couldn't check" in rule
    assert "Never tell them that it works." in rule


def test_a_search_doesnt_carry_their_name_or_the_new_part(page: str) -> None:
    """A search box belongs to someone else."""
    (rule,) = re.findall(r"^.*Never put in their name.*$", page, re.MULTILINE)

    assert "the part of the idea that's new" in rule


def test_an_app_that_does_the_whole_job_comes_first(page: str) -> None:
    """Building nothing can be the best end, and it's theirs to choose."""
    (rule,) = re.findall(
        r"^\*\*If one of them does the whole job.*$", page, re.MULTILINE
    )

    assert "before any more questions" in rule
    assert "save their answer and stop there" in rule
    assert "don't bring it up again" in rule


def test_the_skill_and_the_page_give_the_same_order(page: str) -> None:
    """Someone who reads only the skill would ask the questions first."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    (alone,) = re.findall(r"^1\. \*\*Whether to build it\.\*\*.*$", skill, re.MULTILINE)
    telling = page.split("\n## Tell them\n")[1].split("\n## ")[0]

    assert "so they share one message: the summary, the limits, what you found" in alone
    assert "in one message with the limits of their kind of app" in telling
    assert "It has the summary, what you found and one question" in telling
    assert "What you found goes between the summary and the question." in skill
    assert "The summary comes first, then what you found, then" in telling


def test_one_question_at_most(page: str, shown: str) -> None:
    """A message holds one question, whatever it's about."""
    assert "Ask at most one question about it" in page
    assert shown.count("?") <= 1
