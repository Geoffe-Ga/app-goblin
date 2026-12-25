"""Name the skills that share a name with one of App Goblin's.

An older copy of a skill can answer in place of the one in the plugin. Pass
the names a session can see, or send them on standard input, one on a line:

    python3 find_shadowed_skills.py testing anthropic-skills:decide
"""

import sys
from collections.abc import Iterable
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_NAME = "app-goblin"
GUIDE = "https://github.com/Geoffe-Ga/app-goblin/blob/main/docs/old-skills.md"


def bundled_names(plugin_root: Path) -> set[str]:
    """Return the name of every skill in the plugin."""
    return {path.parent.name for path in (plugin_root / "skills").glob("*/SKILL.md")}


def find_shadowed(visible: Iterable[str], bundled: set[str]) -> list[str]:
    """Return the visible skills from elsewhere that a bundled one shares a name with.

    A name can carry the place it comes from, as in "anthropic-skills:testing",
    or the slash it's typed with.
    """
    shadowed = set()
    for entry in visible:
        skill = entry.strip().removeprefix("/")
        place, _, name = skill.rpartition(":")
        if name in bundled and place != PLUGIN_NAME:
            shadowed.add(skill)
    return sorted(shadowed)


def main(names: list[str] | None = None, plugin_root: Path = PLUGIN_ROOT) -> int:
    """Print the skills that clash and where to read how to turn them off."""
    visible = sys.argv[1:] if names is None else names
    clashes = find_shadowed(visible or sys.stdin, bundled_names(plugin_root))
    if not clashes:
        print("No other skill shares a name with one of App Goblin's.")
        return 0
    print("These share a name with one of App Goblin's skills:")
    print(*(f"- {name}" for name in clashes), sep="\n")
    print(f"How to turn off an older copy: {GUIDE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
