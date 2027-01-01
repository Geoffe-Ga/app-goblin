"""The interview skill says what its script and the step finder expect."""

import json
import re
import shlex
from datetime import date
from pathlib import Path

import interview
import pytest
import yaml
from goblin.interview.answers import (
    ADVICE,
    ANSWERED,
    GUESS,
    LINE,
    SENSITIVE,
    TOPICS,
    read_answers,
)
from goblin.state.look import ANSWERS, WAITING
from goblin.state.steps import Found, name_the_step

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "interview" / "SKILL.md"
# Every skill's description shares one list of about 8,000 characters.
LONGEST_DESCRIPTION = 200


@pytest.fixture(name="text")
def read_skill() -> str:
    """Return the whole skill."""
    return SKILL.read_text(encoding="utf-8")


def test_the_step_finder_names_this_skill(text: str) -> None:
    """A different name would leave the first two steps without a skill."""
    named = yaml.safe_load(text.split("---\n", 2)[1])

    first = name_the_step(Found())
    second = name_the_step(Found(files=frozenset({"IDEA.md"})))

    assert {first.skill, second.skill} == {named["name"]}
    assert len(named["description"]) <= LONGEST_DESCRIPTION


def test_the_command_in_the_skill_is_one_the_script_takes(text: str) -> None:
    """A renamed option would stop the first step."""
    (command,) = re.findall(r"interview\.py\" (idea .*?)\n```", text, re.DOTALL)

    options = interview.build_parser().parse_args(
        shlex.split(command.replace("\\\n", ""))
    )

    assert options.words == Path("words.txt")


def test_the_option_for_the_question_is_one_the_script_takes(text: str) -> None:
    """Answers would be saved without what they answer."""
    (option,) = {*re.findall(r"`(--asked [^`]+)`", text)}

    parsed = interview.build_parser().parse_args(
        shlex.split(f"idea --folder . --words w --summary s --date 2026-12-24 {option}")
    )

    assert parsed.asked == Path("question.txt")


def test_the_form_to_write_by_hand_is_the_scripts_own(text: str) -> None:
    """A plan kept in the chat has to work once it's in a folder."""
    form, answers = re.findall(r"```markdown\n(.*?)```", text, re.DOTALL)
    said = "Every line they wrote, with this mark in front."

    part = interview.entry(said.encode(), b"Your summary.", date(2026, 12, 24))

    assert form.encode() == interview.TITLE + b"\n" + part
    heading, _, *lines = answers.splitlines()
    assert heading == ANSWERED
    assert [found[1] for found in map(LINE.fullmatch, lines) if found] == [
        "1",
        "2",
        "3",
    ]
    assert lines[-1].endswith(GUESS)
    assert "`**App Goblin asked:**`" in text


def test_the_rules_of_a_site_it_needs_are_read_early(text: str) -> None:
    """A plan can rest on something that the site doesn't allow."""
    asking = text.split("\n## 2. Ask about it\n")[1].split("\n## 3.")[0]
    (rule,) = re.findall(r"^\*\*If the app can't work without.*$", asking, re.MULTILINE)
    research = SKILL.parent.parent / "write-spec" / "references" / "research.md"

    assert "open that site's own rules as soon as you know" in rule
    assert "a label on what a program made" in rule
    assert "never that the app is allowed" in rule
    assert "a site's rule that bars it" in asking
    assert "What do the rules of each site" in research.read_text(encoding="utf-8")


def test_the_heading_that_ends_the_interview_is_the_one_looked_for(text: str) -> None:
    """Any other heading would ask the same questions again."""
    named = re.findall(r"`(## [^`]+)`", text)

    assert named == [ANSWERED]
    assert ANSWERS.search(ANSWERED)
    assert not ANSWERS.search(WAITING)


def test_an_example_isnt_written_down_as_a_choice(text: str) -> None:
    """The plan would be built around something they only mentioned."""
    (rule,) = re.findall(
        r"^- \*\*An example settles nothing\.\*\*.*$", text, re.MULTILINE
    )

    assert "for example" in rule
    assert "ask about it, or make your pick a guess" in rule


def test_the_answers_in_the_skill_are_ones_the_script_takes(text: str) -> None:
    """The example is what gets copied, so it has to work."""
    example, sensitive = re.findall(r"```json\n(.*?)```", text, re.DOTALL)

    answers = read_answers([*json.loads(example), json.loads(sensitive)])

    assert tuple(answer.topic for answer in answers) == (*TOPICS, SENSITIVE)
    assert all(f"`{how_far}`" in text for how_far in ADVICE)


def test_other_answers_are_checked_when_who_its_for_changes(text: str) -> None:
    """An app for one person needs no sign-in, and one for strangers does."""
    (rule,) = re.findall(r"^\*\*When who it's for changes,\*\*.*$", text, re.MULTILINE)

    for rests_on_it in ("remembers", "get in", "costs", "sensitive data"):
        assert rests_on_it in rule
    assert "show those lines with the correction" in rule


@pytest.mark.parametrize("command", ["question", "playback", "yes"])
def test_the_other_commands_are_ones_the_script_takes(text: str, command: str) -> None:
    """A renamed option would stop the interview halfway, or at its last step."""
    lines = re.findall(rf"interview\.py\" ({command} .*)", text)
    parser = interview.build_parser()

    assert {parser.parse_args(shlex.split(line)).command for line in lines} == {command}
