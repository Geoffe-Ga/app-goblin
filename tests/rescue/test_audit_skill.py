"""The rescue skill asks first, puts the worst account on top, and changes nothing."""

import re
import shlex
from pathlib import Path

import pytest
import rescue_backup
import rescue_map
import yaml
from goblin.state.steps import Found, name_the_step

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "rescue-audit" / "SKILL.md"
# Every skill's description shares one list of about 8,000 characters.
LONGEST_DESCRIPTION = 200


@pytest.fixture(name="text")
def read_skill() -> str:
    """Return the whole skill."""
    return SKILL.read_text(encoding="utf-8")


def part(text: str, number: int) -> str:
    """Return one numbered part of the skill."""
    return re.split(r"^## \d\. ", text, flags=re.MULTILINE)[number]


def table(text: str) -> list[list[str]]:
    """Return the rows of a table, without its heading."""
    rows = re.findall(r"^\| (.+) \|$", text, re.MULTILINE)
    return [row.split(" | ") for row in rows[1:]]


def test_the_step_finder_names_this_skill(text: str) -> None:
    """A different name would leave a half-built app without a skill."""
    named = yaml.safe_load(text.split("---\n", 2)[1])

    assert name_the_step(Found(half_built=True)).skill == named["name"]
    assert named["description"].startswith(
        "Use when the start skill finds a half-built"
    )
    assert len(named["description"]) <= LONGEST_DESCRIPTION


def test_it_opens_with_two_questions(text: str) -> None:
    """What it was built with, and who can sign in. A form would scare people off."""
    questions = re.findall(r"^> \d\. (.+)$", part(text, 1), re.MULTILINE)

    assert len(questions) == 2
    assert questions[0].startswith("What did you build it with?")
    assert questions[1].startswith("Who can sign in")
    assert "even if they've left" in questions[1]


def test_an_account_that_only_a_former_helper_holds_comes_first(text: str) -> None:
    """The person can lose their app through it any day."""
    accounts = part(text, 2)
    order = re.findall(r"^\d\. \*\*(.+?)\*\*", accounts, re.MULTILINE)
    (example,) = re.findall(r"```markdown\n(.*?)```", accounts, re.DOTALL)
    holders = [row[1] for row in table(example)]

    assert order == [
        "Only someone who has left.",
        "Not known,",
        "Someone who has left, and the person too.",
        "Only people who should.",
    ]
    assert holders == [
        "only the contractor, who has left",
        "not known",
        "the owner, and the contractor, who has left",
        "only the owner",
    ]


def test_the_command_in_the_skill_is_one_the_script_takes(text: str) -> None:
    """A renamed option would stop the rescue at its map."""
    (command,) = re.findall(r"rescue_map\.py\" (.+)", text)

    options = rescue_map.build_parser().parse_args(shlex.split(command))

    assert options.save.name == "MAP.md"
    assert not options.save.is_relative_to(options.app)


def test_nothing_changes_and_no_password_is_asked_for(text: str) -> None:
    """The two promises that let a person say yes to this."""
    assert "**Change nothing in the app, its accounts or its live site.**" in text
    assert "never for a password" in part(text, 1)
    assert "**Nobody is removed yet, and nothing is moved.**" in part(text, 2)


def test_the_backup_commands_are_ones_the_script_takes(text: str) -> None:
    """The same file is made and then proved."""
    commands = re.findall(r"rescue_backup\.py\" (.+)", part(text, 5))
    parser = rescue_backup.build_parser()

    made, proved = (parser.parse_args(shlex.split(command)) for command in commands)

    assert made.run is rescue_backup.run_make
    assert proved.run is rescue_backup.run_prove
    assert made.to == proved.backup
    assert not made.to.is_relative_to(made.app)


def test_nothing_changes_before_the_backup_is_proved(text: str) -> None:
    """The rule that every later step leans on."""
    backup = part(text, 5)

    assert "**Until the backup is proved, nothing in the app changes.**" in backup
    assert "Run `prove` again at the start of each later step" in backup
    assert "Keep it out of every repo and every public page." in backup
