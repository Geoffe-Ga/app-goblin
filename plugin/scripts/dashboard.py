"""Make a page of a person's apps: the step each one is on, and what waits on them.

    --page FILE    where to write it

Everything comes from GitHub, as in "app_status.py show", and nothing there changes.

Exit codes: 0 done, 1 GitHub failed, no key or no place to write, 2 wrong command,
3 the list of apps is out of reach.
"""

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from goblin.github.client import API, Client, HelperError
from goblin.status.board import write_page
from goblin.status.registry import read_apps
from goblin.status.report import report


def build_parser() -> argparse.ArgumentParser:
    """Describe the command."""
    parser = argparse.ArgumentParser(
        description="Make a page of a person's apps, from what GitHub shows."
    )
    parser.add_argument("--page", type=Path, required=True, help="where to write it")
    return parser


def main(
    argv: list[str] | None = None, api: str = API, now: datetime | None = None
) -> int:
    """Read every app, and write the page."""
    options = build_parser().parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    client = Client(key, api)
    try:
        page = write_page(report(client, read_apps(client)), now or datetime.now(UTC))
        options.page.write_text(page, encoding="utf-8")
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except OSError as error:
        print(f"The page wasn't written: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {options.page}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
