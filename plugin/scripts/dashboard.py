"""Say which step each of a person's apps is on, and what waits on them.

    --page FILE    draw the same on a page too

The text always comes, whatever happens to the page. Everything is from GitHub, as in
"app_status.py show", and nothing there changes.

Exit codes: 0 done, 1 GitHub failed, no key, or only the text could be made, 2 wrong
command, 3 the list of apps is out of reach.
"""

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from goblin.github.client import API, Client, HelperError
from goblin.status.board import write_page, write_text
from goblin.status.registry import read_apps
from goblin.status.report import report


def build_parser() -> argparse.ArgumentParser:
    """Describe the command."""
    parser = argparse.ArgumentParser(
        description="Say how a person's apps are doing, from what GitHub shows."
    )
    parser.add_argument("--page", type=Path, help="draw the same on a page too")
    return parser


def main(
    argv: list[str] | None = None, api: str = API, now: datetime | None = None
) -> int:
    """Read every app, print the text, and write the page if one is wanted."""
    options = build_parser().parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    client = Client(key, api)
    try:
        found = report(client, read_apps(client))
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    read_at = now or datetime.now(UTC)
    print(write_text(found, read_at))
    if options.page:
        try:
            options.page.write_text(write_page(found, read_at), encoding="utf-8")
        except OSError as error:
            print(f"The page wasn't written: {error}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
