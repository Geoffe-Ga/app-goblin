"""Tell a new session that App Goblin is installed and how to start it."""

import json
import sys
from pathlib import Path

from show_version import PLUGIN_ROOT, read_version


def greeting(plugin_root: Path) -> str:
    """Return the one line a new session gets."""
    try:
        version = read_version(plugin_root)
    except (OSError, ValueError):
        return (
            "App Goblin is installed but damaged. Remove the plugin and add it again."
        )
    return (
        f"App Goblin {version} is installed. "
        'To use it, say "build me an app" or "where were we".'
    )


def main(plugin_root: Path = PLUGIN_ROOT) -> int:
    """Print the line as hook output. Always succeeds, so no session is held up."""
    output = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": greeting(plugin_root),
        }
    }
    print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
