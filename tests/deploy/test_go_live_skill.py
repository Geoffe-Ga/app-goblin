"""The go-live skill gives commands that its scripts take."""

import argparse
import re
import shlex
from pathlib import Path

import approvals
import check_back
import cost_note
import deploy
import pytest
import yaml
from goblin.approvals.store import COVERS
from goblin.deploy.prepare import Settings
from goblin.state.steps import Found, name_the_step

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "go-live" / "SKILL.md"
PAGES = SKILL.parent / "references"
A_COMMIT = re.compile(r"\b[A-Z_]+_COMMIT\b")
COMMAND = re.compile(
    r'python3 "(?:\$\{CLAUDE_PLUGIN_ROOT\}|PLUGIN_FOLDER)/scripts/(\w+)\.py" (.*)'
)


def fill(words: str) -> str:
    """Put a value where a script wants more than a name."""
    return (
        A_COMMIT.sub("0" * 40, words)
        .replace("DOLLARS", "5")
        .replace("--worth-file FILE", f"--worth-file {__file__}")
        .replace("YYYY-MM-DD", "2027-03-25")
    )


@pytest.fixture(name="text")
def read_skill() -> str:
    """Return the whole skill."""
    return SKILL.read_text(encoding="utf-8")


def test_the_step_finder_names_this_skill(text: str) -> None:
    """A different name would leave the launch without a skill."""
    files = ("IDEA", "DECISIONS", "SPEC", "SCOPE", "DESIGN")
    found = Found(
        files=frozenset(f"{name}.md" for name in files),
        interview_done=True,
        has_repo=True,
        issues="closed",
    )

    named = yaml.safe_load(text.split("---\n", 2)[1])

    assert named["name"] == name_the_step(found).skill


def test_every_command_is_one_the_scripts_take(text: str) -> None:
    """A renamed option would stop the person halfway."""
    next_idea = argparse.ArgumentParser()
    next_idea.add_argument("stop", choices=COVERS)
    next_idea.add_argument("--folder", required=True)
    parsers = {
        "deploy": deploy.build_parser(),
        "cost_note": cost_note.build_parser(["railway"]),
        "check_back": check_back.build_parser(),
        "approvals": approvals.build_parser(),
        "next_idea": next_idea,
    }
    pages = [page.read_text(encoding="utf-8") for page in PAGES.glob("*.md")]
    commands = COMMAND.findall("\n".join([text, *pages]))

    assert {script for script, _ in commands} == {*parsers}
    for script, words in commands:
        parsers[script].parse_args(shlex.split(fill(words)))


def test_the_example_of_a_server_is_one_the_script_takes(text: str) -> None:
    """People copy the example and change it."""
    (example,) = re.findall(r"like `(\w+\.\w+:\w+)`", text)

    assert Settings("Salon", "example/salon", example)


def test_every_page_the_skill_points_to_exists(text: str) -> None:
    """A link that leads nowhere would leave out a rule."""
    links = re.findall(r"\]\((references/[^)]+)\)", text)

    assert {SKILL.parent / link for link in links} == {*PAGES.glob("*.md")}


def test_the_cost_and_the_yes_come_before_railway(text: str) -> None:
    """Nobody should find out what it costs from a bill."""
    places = [
        text.index(words)
        for words in (
            "cost_note.py",
            "wait for their yes",
            "## 3. Put it on Railway",
            "### The alert for the bill",
            '/scripts/deploy.py" live',
        )
    ]

    assert places == sorted(places)


def test_a_build_ends_with_one_link_for_feedback() -> None:
    """It comes once, after the launch, and warns that everybody can read it."""
    text = (PAGES / "launch.md").read_text(encoding="utf-8")
    link = "https://github.com/Geoffe-Ga/app-goblin/issues/new"
    _, opening, after = text.partition("\n## 5. Open it\n")
    closing, _, rest = after.partition("\n## ")

    assert opening
    assert closing.count(link) == 1
    assert "Everybody can read it there" in closing
    assert link not in rest
