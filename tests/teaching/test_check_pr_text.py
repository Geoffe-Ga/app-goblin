"""A pull request says what changed, why, and how to take it back."""

import re
from pathlib import Path

import check_pr_text
import pytest

PLUGIN = Path(__file__).parents[2] / "plugin"
TEMPLATE = PLUGIN / "templates" / "pull_request.md"
WHOLE = """\
**What changed for you:** Customers can cancel a booking until the day before.

**Why:** They had to call the salon.

**How to undo it:** Revert this pull request. Canceled bookings stay canceled.

Closes #12
"""


def check(tmp_path: Path, text: str) -> int:
    """Run the command on a text."""
    path = tmp_path / "text.md"
    path.write_text(text, encoding="utf-8")
    return check_pr_text.main([str(path)])


def test_a_whole_text_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The three parts are all it asks for."""
    assert check(tmp_path, WHOLE) == 0
    assert capsys.readouterr().out == "Every part is there.\n"


@pytest.mark.parametrize("name", check_pr_text.PARTS)
@pytest.mark.parametrize("left", ["", "**{}:**", "**{}:** TBD"])
def test_a_text_without_one_part_fails(
    tmp_path: Path, name: str, left: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The way back is the part that gets left out, and the one that's needed."""
    text = re.sub(rf"\*\*{name}:\*\*.*", left.format(name), WHOLE)

    assert check(tmp_path, text) == 1
    assert capsys.readouterr().err == f"The text doesn't say **{name}:**.\n"


def test_the_template_fails_until_its_filled_in(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its hints are for the writer, and GitHub hides them from everyone else."""
    template = TEMPLATE.read_text(encoding="utf-8")
    filled = re.sub(r"<!--.*?-->", "Some words.", template)

    assert check(tmp_path, template) == 1
    assert len(capsys.readouterr().err.splitlines()) == len(check_pr_text.PARTS)
    assert check(tmp_path, filled) == 0


def test_the_page_names_the_template_and_the_check() -> None:
    """Nobody would use a template that no page mentions."""
    page = (PLUGIN / "references" / "teaching.md").read_text(encoding="utf-8")

    assert f"${{CLAUDE_PLUGIN_ROOT}}/templates/{TEMPLATE.name}`" in page
    assert '/scripts/check_pr_text.py" text.md' in page
