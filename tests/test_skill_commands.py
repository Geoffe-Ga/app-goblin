"""Every command of the GitHub helper that a skill shows is one it takes."""

import re
import shlex
from pathlib import Path

import github
import pytest

SKILLS = Path(__file__).parent.parent / "plugin" / "skills"
COMMAND = re.compile(
    r'python3 "(?:\$\{CLAUDE_PLUGIN_ROOT\}|PLUGIN_FOLDER)/scripts/github\.py" '
    r"((?:[^\n\\]|\\\n)+)"
)
# What a skill writes where the real thing goes.
STAND_INS = (
    (r'"\$\(git [^)]*\)"|\bCOMMIT\b', "ab" * 20),
    (r"\b(?:(?:EPIC_)?NUMBER|NNN|EPIC|JOB_ID|THREAD)\b(?=\s|$)", "7"),
    (r"--body-file \S+", f"--body-file {__file__}"),
)


def shown_commands() -> list[tuple[str, str]]:
    """Return each command with the page that shows it."""
    return [
        (page.relative_to(SKILLS).as_posix(), command.replace("\\\n", " ").strip())
        for page in sorted(SKILLS.rglob("*.md"))
        for command in COMMAND.findall(page.read_text(encoding="utf-8"))
    ]


def test_the_skills_show_commands() -> None:
    """If the pattern above stopped matching, the test below would check nothing."""
    pages = {page for page, _ in shown_commands()}

    assert {"address-feedback/SKILL.md", "ci-debugging/SKILL.md"} <= pages
    assert "first-time-setup/references/first-pull-request.md" in pages


@pytest.mark.parametrize("page, command", shown_commands())
def test_the_helper_takes_the_command(page: str, command: str) -> None:
    """A renamed command or option would stop the person halfway."""
    for pattern, stand_in in STAND_INS:
        command = re.sub(pattern, stand_in, command)

    assert github.build_parser().parse_args(shlex.split(command)), page
