"""The bundled decide skill fits this plugin, and its page works anywhere.

The skill's source is well-worn-tools, where Chrome checks the page for
accessibility and by keyboard alone. These are the parts a wrong copy would lose.
"""

import json
import re
import shlex
import subprocess  # nosec B404 - runs the plugin's own builder on a file made here
import sys
from pathlib import Path

import approvals
import decisions
import pytest

SKILL = Path(__file__).parents[2] / "plugin/skills/decide"


@pytest.fixture(name="page", scope="module")
def build_page(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Build the example in the skill's own description of a sheet."""
    folder = tmp_path_factory.mktemp("page")
    schema = (SKILL / "references/schema.md").read_text(encoding="utf-8")
    example = schema.split("## Minimal example")[1].split("```json\n")[1]
    sheet, page = folder / "sheet.json", folder / "page.html"
    sheet.write_text(json.dumps(json.loads(example.split("\n```")[0])), "utf-8")
    builder = str(SKILL / "scripts/build.py")
    command = [sys.executable, "-I", builder, str(sheet), "--out", str(page)]
    subprocess.run(command, check=True, capture_output=True)  # nosec B603
    return page.read_text(encoding="utf-8")


def test_the_page_is_whole(page: str) -> None:
    """A host that takes only whole documents takes it, and a phone sizes it."""
    assert page.startswith('<!DOCTYPE html>\n<html lang="en">')
    assert (
        '<meta name="viewport" content="width=device-width, initial-scale=1">' in page
    )
    assert page.endswith("</body>\n</html>\n")


def test_the_page_offers_a_way_to_copy_by_hand(page: str) -> None:
    """Many app views refuse to copy for a page."""
    assert "The text below is selected: press Ctrl+C or ⌘C, or hold it" in page


def test_the_commands_in_the_skill_are_ones_the_script_has() -> None:
    """The text and the script live in two repos, so one can change alone."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8").replace("\\\n", " ")
    commands = re.findall(r"decisions\.py\" (.+)", text)
    assert {command.split()[0] for command in commands} == {"apply", "add-default"}
    for command in commands:
        decisions.build_parser().parse_args(shlex.split(command))
    options = "--folder <project> --issue <file>"
    assert f"decisions.py ready {options}" in text
    decisions.build_parser().parse_args(shlex.split(f"ready {options}"))
    (shown,) = re.findall(r"approvals\.py\" (.+?)`", text)
    approvals.build_parser().parse_args(shlex.split(shown))
