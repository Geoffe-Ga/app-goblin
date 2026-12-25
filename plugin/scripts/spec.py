"""Turn an app's spec from data into a page.

    write --folder APP   make docs/goblin/SPEC.md from docs/goblin/spec.json

APP is the app's repo, or the folder where its planning files wait. The page is
always made from the data. One that someone changed by hand isn't replaced.

Exit codes: 0 written, 1 nothing was written, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.spec.data import SpecError, read_spec
from goblin.spec.page import save_page


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Turn an app's spec from data into a page."
    )
    writing = parser.add_subparsers(required=True).add_parser(
        "write", help="make SPEC.md from spec.json"
    )
    writing.add_argument(
        "--folder", type=Path, required=True, help="the app's repo or folder"
    )
    writing.set_defaults(run=run_write)
    return parser


def run_write(options: argparse.Namespace) -> str:
    """Make the page, and return what to tell the person."""
    spec = read_spec(options.folder)
    page = save_page(options.folder, spec)
    return (
        f"Wrote {page}. Features: {len(spec.features)}. "
        f"Issues at the widest: about {spec.widest}."
    )


def main(arguments: list[str] | None = None) -> int:
    """Run one command, or say why nothing was written."""
    options = build_parser().parse_args(arguments)
    try:
        print(options.run(options))
    except (SpecError, OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
