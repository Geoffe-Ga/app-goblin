"""The page that the bundled decide skill builds works wherever it's opened.

Its source is well-worn-tools, where Chrome checks it for accessibility and by
keyboard alone. These are the parts that a wrong copy would lose.
"""

import json
import subprocess  # nosec B404 - runs the plugin's own builder on a file made here
import sys
from pathlib import Path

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
