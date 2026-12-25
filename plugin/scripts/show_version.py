"""Print which version of App Goblin is installed."""

import json
import re
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
# The caps on length keep a damaged manifest from flooding whoever prints it.
VERSION = re.compile(r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}")


def read_version(plugin_root: Path) -> str:
    """Return the version in the plugin's manifest.

    Raises:
        OSError: The manifest can't be opened.
        ValueError: The manifest isn't JSON, or holds no x.y.z version.
    """
    path = plugin_root / ".claude-plugin" / "plugin.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except RecursionError as error:
        raise ValueError(f"{path} is nested too deeply") from error
    version = manifest.get("version") if isinstance(manifest, dict) else None
    if not isinstance(version, str) or not VERSION.fullmatch(version):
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
