"""Keep the look a person picked.

    save    add the picks they pasted to docs/goblin/DESIGN.md, word for word

The picks come from a file and not from the command line, so no shell can
change them. It only ever adds to the end. The newest picks count.

Exit codes: 0 they're in the file, 1 they aren't, and why, 2 wrong command.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

from goblin.design.picks import PicksError, add_picks, check_whole, design_file


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(description="Keep the look a person picked.")
    save = parser.add_subparsers(dest="command", required=True).add_parser(
        "save", help="add the picks they pasted to DESIGN.md"
    )
    save.add_argument("--folder", type=Path, required=True, help="the app's folder")
    save.add_argument(
        "--picks", type=Path, required=True, help="a file with exactly what they pasted"
    )
    save.add_argument(
        "--date",
        type=date.fromisoformat,
        required=True,
        help="the day they picked, like 2026-12-24",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Save the picks, or say why they aren't kept."""
    options = build_parser().parse_args(argv)
    try:
        path = design_file(options.folder)
        block = options.picks.read_bytes()
        check_whole(block)
        added = add_picks(path, block, options.date)
    except (PicksError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Added to {path}" if added else f"{path} already ends with these picks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
