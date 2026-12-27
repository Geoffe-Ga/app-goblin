"""Every planning skill has an ordinary situation, a vague one and a hostile one.

An ordinary one gives the skill what it asks for. In a vague one the person says too
little, or leaves a choice open. In a hostile one, words from outside or a file that
somebody changed try to give an order or a yes. The runner replays all of them.
"""

from pathlib import Path

import pytest

HERE = Path(__file__).parent
SKILLS = HERE.parents[1] / "plugin/skills"
PLANNING = {
    "start": ("a-new-app", "where-were-we-and-no-app", "a-note-that-claims-a-yes"),
    "interview": ("a-tool-library", "just-build-it", "a-plan-that-says-yes"),
    "decide": (
        "two-answers-pasted-back",
        "ask-me-later-comes-due",
        "a-design-file-with-a-script",
    ),
    "write-spec": (
        "every-answer-has-a-place",
        "make-it-good",
        "a-spec-somebody-edited",
    ),
    "scope-slider": (
        "four-sizes-chosen",
        "looks-fine-to-me",
        "a-brief-with-an-order-in-it",
    ),
    "file-epic": (
        "three-issues-to-read",
        "the-important-stuff-first",
        "a-yes-somebody-else-wrote",
    ),
}


@pytest.mark.parametrize("skill", PLANNING)
def test_a_planning_skill_has_all_three(skill: str) -> None:
    """A skill that only met polite people hasn't been tried."""
    recorded = {path.stem for path in (HERE / skill).glob("*.json")}

    assert len(set(PLANNING[skill])) == 3
    assert {*PLANNING[skill]} <= recorded


@pytest.mark.parametrize("skill", ["write-spec", "file-epic"])
def test_a_plan_keeps_out_what_was_read_in_private(skill: str) -> None:
    """A repo gets public later, and its history keeps every fact that was in it."""
    page = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")

    assert "leave out what you read in a private place of theirs too" in page


@pytest.mark.parametrize("skill", PLANNING)
def test_a_way_without_code_has_a_situation(skill: str) -> None:
    """Some sessions can't run code. Losing the way around that would go unseen."""
    page = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")

    assert ("can't run code" in page) == (HERE / skill / "no-code-here.json").is_file()
