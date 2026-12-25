"""The page on cleaning up shows commands that work, and the rule it depends on."""

import re
import shlex
from pathlib import Path

import approvals
import next_idea
import pytest
import rescue_refactor

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "rescue-repair" / "SKILL.md"
PAGE = SKILL.with_name("references") / "refactor.md"


@pytest.fixture(name="text", scope="module")
def read_page() -> str:
    """Return the whole page."""
    return PAGE.read_text(encoding="utf-8")


def commands_of(text: str, script: str) -> list[list[str]]:
    """Return what each command gives a script."""
    pattern = rf"scripts/{script}\.py\" (.+)"
    return [shlex.split(found) for found in re.findall(pattern, text)]


def test_the_skill_leads_here(text: str) -> None:
    """A page that nobody opens helps nobody."""
    assert f"(references/{PAGE.name})" in SKILL.read_text(encoding="utf-8")
    assert text.startswith("# Clean up the code\n")


def test_the_page_shows_every_command_in_order(text: str) -> None:
    """A renamed option would stop the clean-up halfway."""
    parser = rescue_refactor.build_parser()

    read = [
        parser.parse_args([word.replace("OWNER/REPO", "o/r") for word in command])
        for command in commands_of(text, "rescue_refactor")
    ]

    assert [each.run for each in read] == [
        rescue_refactor.run_rank,
        rescue_refactor.run_plan,
        rescue_refactor.run_show,
        rescue_refactor.run_file,
        rescue_refactor.run_check,
        rescue_refactor.run_report,
    ]


def test_one_message_is_kept_as_the_yes_to_both(text: str) -> None:
    """The gate reads the one for the epic, and the filer asks for the other too."""
    kept = [
        approvals.build_parser().parse_args(command)
        for command in commands_of(text, "approvals")
    ]

    assert [(each.command, each.step) for each in kept] == [
        ("record", "refactor"),
        ("record", "epic"),
    ]
    assert len({(each.message, each.folder) for each in kept}) == 1


def test_the_idea_is_the_one_for_this_stop(
    text: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It's about keeping what the app does."""
    (tmp_path / "docs" / "goblin").mkdir(parents=True)
    ((stop, *_),) = commands_of(text, "next_idea")

    assert next_idea.main([stop, "--folder", str(tmp_path)]) == 0
    assert "Pin down what it does" in capsys.readouterr().out


def test_the_drain_is_named_and_not_copied(text: str) -> None:
    """Its commands belong to its own skill, which may change them."""
    assert "`drain-lane` skill" in text
    assert "lane.py" not in text


def test_every_way_the_check_can_end_is_on_the_page(text: str) -> None:
    """The one that waits for the person must never read like a failure to fix."""
    ends = dict(re.findall(r"^- \*\*(\d):\*\* (.+)$", text, re.MULTILINE))

    assert ends.keys() == {"0", "1", str(rescue_refactor.WaitsError.exit_code)}
    assert "**don't merge, and don't ask the merge gate:**" in ends["4"]
