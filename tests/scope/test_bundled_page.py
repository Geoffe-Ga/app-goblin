"""The page that the bundled scope-slider skill builds works wherever it's opened.

Its source is well-worn-tools, where Chrome checks it for accessibility and by
keyboard alone. These are the parts that a wrong copy would lose.
"""

import re
import shlex
import subprocess  # nosec B404 - runs the plugin's own builder on a file it ships
import sys
from pathlib import Path

import pytest
import scope

SKILL = Path(__file__).parents[2] / "plugin/skills/scope-slider"


@pytest.fixture(name="slider", scope="module")
def build_page(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Build the skill's own example."""
    path = tmp_path_factory.mktemp("slider") / "page.html"
    builder = str(SKILL / "scripts/build.py")
    example = str(SKILL / "references/example-sheet.json")
    command = [sys.executable, "-I", builder, example, "--out", str(path)]
    subprocess.run(command, check=True, capture_output=True)  # nosec B603
    return path.read_text(encoding="utf-8")


def test_the_page_is_whole(slider: str) -> None:
    """A host that takes only whole documents takes it, and a phone sizes it."""
    assert slider.startswith('<!DOCTYPE html>\n<html lang="en">')
    assert (
        '<meta name="viewport" content="width=device-width, initial-scale=1">' in slider
    )
    assert slider.endswith("</body>\n</html>\n")


def test_each_slider_has_buttons_and_words_for_a_screen_reader(slider: str) -> None:
    """Dragging is one way of several."""
    assert 'step(-1, "Smaller", MINUS)' in slider
    assert 'step(1, "Bigger", "+")' in slider
    assert '"aria-label": "Scope of " + f.name' in slider
    assert 'input.setAttribute("aria-valuetext", ' in slider


def test_the_page_offers_a_way_to_copy_by_hand(slider: str) -> None:
    """Many app views refuse to copy for a page."""
    assert "The text below is selected: press Ctrl+C or " in slider


def test_the_commands_in_the_skill_are_ones_the_script_has() -> None:
    """The text and the script live in two repos, so one can change alone."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    commands = re.findall(r"scope\.py\" (.+)", text)
    assert [command.split()[0] for command in commands] == ["apply", "change"]
    for command in commands:
        scope.build_parser().parse_args(shlex.split(command))
