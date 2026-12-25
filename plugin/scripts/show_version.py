"""Print which version of App Goblin is installed."""

import json
import re
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent


def read_version(plugin_root: Path) -> str:
    """Return the version in the plugin's manifest.

    Raises:
        OSError: The manifest can't be opened.
        ValueError: The manifest isn't JSON, or holds no x.y.z version.
    """
    path = plugin_root / ".claude-plugin" / "plugin.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    version = manifest.get("version") if isinstance(manifest, dict) else None
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"no version in {path}")
    return version


def main(plugin_root: Path = PLUGIN_ROOT) -> int:
    """Print the version, or say how to repair the install."""
    try:
        version = read_version(plugin_root)
    except (OSError, ValueError):
        print(
            "App Goblin can't read its own version. "
            "Remove the plugin and add it again.",
            file=sys.stderr,
        )
        return 1
    print(f"App Goblin {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
