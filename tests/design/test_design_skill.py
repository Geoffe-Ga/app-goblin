"""The design skill gives commands that the script takes."""

import re
import shlex
from pathlib import Path

import design

SKILLS = Path(__file__).parents[2] / "plugin" / "skills"
SKILL = SKILLS / "decide-design" / "SKILL.md"
COMMAND = re.compile(r'python3 "\$\{CLAUDE_PLUGIN_ROOT\}/scripts/design\.py" (.*)')
# What the skill writes where the real thing goes.
STAND_INS = (
    (r"<kind>", "shop"),
    (r"<today>", "2026-12-24"),
    (r"<#[^>]+>", "#1a2b3c"),
    (r"<[^>]+>(?:\.\.\.)?", "it"),
)


def test_every_command_is_one_the_script_takes() -> None:
    """A renamed option would stop the person halfway."""
    commands = COMMAND.findall(SKILL.read_text(encoding="utf-8"))
    parser = design.build_parser()

    names = set()
    for command in commands:
        for pattern, stand_in in STAND_INS:
            command = re.sub(pattern, stand_in, command)
        names.add(parser.parse_args(shlex.split(command)).command)

    assert names == {
        *("suggest", "start", "brand", "kit", "tokens", "draw", "look", "raw"),
        *("check", "save"),
    }


def test_the_other_skill_it_sends_people_to_is_here() -> None:
    """A test with real people comes after the look, and has a skill of its own."""
    assert "App Goblin's `side-by-side` skill" in SKILL.read_text(encoding="utf-8")
    assert (SKILLS / "side-by-side" / "SKILL.md").is_file()
