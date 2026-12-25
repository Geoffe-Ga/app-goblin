"""The status skill answers to its question, and to nothing the start skill does."""

from pathlib import Path

import yaml

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "app-status" / "SKILL.md"
# The room for descriptions is shared by every skill, and it's nearly used up.
ROOM = 200


def test_the_description_opens_on_its_question_and_stays_short() -> None:
    """Claude picks a skill by its description and nothing else."""
    _, frontmatter, _ = SKILL.read_text(encoding="utf-8").split("---\n", 2)
    description = str(yaml.safe_load(frontmatter)["description"])

    assert description.startswith('Use when someone asks "how are my apps?"')
    assert "Do NOT use to carry on with one app (use start)" in description
    assert len(description) < ROOM
