"""The skill covers every step the script can name, after the scope check."""

import re
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "repo-setup"
STEPS = ["Starter", "Checks", "First pull request", "Reviewer", "Protection", "Done"]
# Every skill's description shares one list of about 8,000 characters.
ROOM = 100


@pytest.fixture(name="words")
def read_skill() -> str:
    """Return the skill's page."""
    return (SKILL / "SKILL.md").read_text(encoding="utf-8")


def test_the_scope_is_checked_before_anything_else(words: str) -> None:
    """Without a settled scope there's nothing to set up."""
    commands = re.findall(r"^ *python3 .+/scripts/(\S+)\" (\S+)", words, re.MULTILINE)

    assert commands[0] == ("spec.py", "ready")


def test_every_step_has_its_part_in_order(words: str) -> None:
    """The script names a step, and that name is where to read on."""
    assert re.findall(r"^### `(.+)`$", words, re.MULTILINE) == STEPS


def test_the_page_comes_before_the_first_push(words: str) -> None:
    """The starter skips the review, so nobody may be surprised by it."""
    order = ['setup.py" choose', "ask setup", "record setup", 'setup.py" starter']
    places = [words.index(command) for command in order]

    assert places == sorted(places)


def test_the_description_leaves_room_for_the_others() -> None:
    """Claude drops descriptions when the list gets too long."""
    page = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    [description] = re.findall(r"^description: (.+)$", page, re.MULTILINE)

    assert description.startswith("Use when ")
    assert len(description) < ROOM


def test_the_lock_by_hand_asks_for_the_same_things() -> None:
    """Somebody who clicks through GitHub ends up with the script's lock."""
    page = (SKILL / "references" / "protection.md").read_text(encoding="utf-8")

    for part in (
        "`App Goblin: main branch`",
        "**Include default branch**",
        "**Restrict deletions** and **Block force pushes**",
        "**Require a pull request before merging**",
        "`Claude review`",
    ):
        assert part in page
