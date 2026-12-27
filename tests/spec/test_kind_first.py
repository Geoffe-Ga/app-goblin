"""Nobody sizes a whole plan before they hear that it ends there."""

from tests.spec.conftest import SKILL


def test_a_kind_that_cant_be_built_is_named_before_the_first_feature() -> None:
    """Choosing the sizes takes an hour, and the wall would come after it."""
    parts = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("\n## ")
    (read,) = (part for part in parts if part.startswith("1. "))
    (save,) = (part for part in parts if part.startswith("8. "))

    assert 'scripts/packs.py" ready KIND' in read
    assert "Tell them now, before you list a feature" in read
    assert "App Goblin builds nothing after this yes" in save
