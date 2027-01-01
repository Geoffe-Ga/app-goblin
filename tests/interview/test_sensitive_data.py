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
    """Return the cells of every table about the kinds, without the headings."""
    found = re.findall(r"^\| Kind .*\n(?:^\|.*\n)+", text, re.MULTILINE)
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


def test_the_choice_and_the_waiting_yes_are_in_the_play_back(skill: str) -> None:
    """Someone who asks a lawyer first isn't rushed past that."""
    play_back = skill[skill.index("## 3. Play it back") :]

    assert "hold sensitive data, add a topic for it" in play_back
    assert (
        "If they chose to get advice first, it waits until they've had it" in play_back
    )


def test_a_real_persons_details_are_left_out_before_the_first_save(
    skill: str, page: str
) -> None:
    """The file can end up in a public repo, and git forgets nothing."""
    (rule,) = re.findall(
        r"^\*\*If they tell you something private.*$", skill, re.MULTILINE
    )

    assert "`[a name was here]`" in rule
    assert "before you save anything" in rule
    assert "only if they ask you to" in rule
    assert "`[a child under 10]`" in rule
    for detail in ("an address", "a birthday", "a child's age", "the full name"):
        assert detail in rule
    assert "real person's private details left out, as the skill says" in page


def test_both_pages_give_the_same_order(skill: str, page: str) -> None:
    """The warning goes alone, because the answer can change the questions."""
    before = skill.split("**Some things come before the first question,**")[1]
    build, sensitive = re.findall(r"^\d\. .*$", before, re.MULTILINE)[:2]

    assert build.startswith("1. **Whether to build it.**")
    assert sensitive.startswith("2. **Sensitive data,** in a message of its own.")
    assert "says that a line is enough" in sensitive
    assert "so your questions wait" in page
    assert "Only one thing goes before it: whether to build the app at all" in page
    assert "Say that line above your next question" in page


def test_two_sisters_with_a_word_game_arent_sent_to_a_lawyer(page: str) -> None:
    """Advice that's plainly too much teaches people to skip it."""
    small = page.split("**A line is enough,**")[1].split("## Then it's their choice")[0]

    assert "A few people who know each other use it" in small
    assert "a first name and a score" in small
    assert "It stops being small when strangers can join" in small


def test_what_an_app_can_see_and_a_key_are_noticed_too(skill: str, page: str) -> None:
    """Neither one shows in a list of what the app stores."""
    reach = page.split("\n## Look at what it can reach too\n")[1].split("\n## ")[0]
    risks = re.findall(r"^- \*\*.*$", reach, re.MULTILINE)

    assert "can see what people open, holds a key of theirs or helps them" in skill
    assert "read every page someone opens" in risks[0]
    assert "can spend their money" in risks[1]
    assert "can't be taken back" in risks[2]
    assert "leaves the last press to the person" in risks[2]
    assert all("A way to need less:" in risk for risk in risks)
    assert "**A line is enough** when" in reach
    assert "take it as identity" in reach
    assert "Take a post that nobody read first the same way." in reach


def test_needing_less_says_at_once_what_still_waits(page: str) -> None:
    """Someone with no lawyer would hear it after ten questions."""
    (choice,) = re.findall(r"^- \*\*Need less:\*\*.*$", page, re.MULTILINE)

    assert "no advice is needed" in choice
    assert "tell them now that no real person's information goes in" in choice


def test_the_interview_goes_on_where_it_was(page: str) -> None:
    """It can come up in any answer, and not only in the first idea."""
    assert "whenever it comes up" in page
    assert "go on where you were" in page
    assert "also when the questions are used up" in page


def test_a_try_out_leads_back_to_the_advice(page: str) -> None:
    """Made-up people are a way to wait, and not a way around it."""
    (choice,) = re.findall(r"^- \*\*Try it with made-up people:.*$", page, re.MULTILINE)

    assert "Bring the advice up again when they want real people to use it." in choice


def test_the_example_promises_nothing(page: str) -> None:
    """Nobody checked, so nobody can say it."""
    example = page.split("## An example\n")[1].lower()

    assert not re.search(r"\b(?:safe|secure|legal|compliant)\b", example)
    assert "Never call the app safe, legal or compliant." in page
