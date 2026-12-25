"""Make a rescued app easy to change, one small step at a time.

    rescue_refactor.py rank --app FOLDER

`rank` says which files are the most tangled, change the most and hold up the most of
the app, the one to start with first. It only reads.

Exit codes: 0 done. 1 the app can't be read. 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.rescue.files import read_app
from goblin.rescue.refactor.ranking import describe, rank


def run_rank(options: argparse.Namespace) -> str:
    """Say which files to clean up first, and why."""
    return describe(rank(options.app, read_app(options.app)))


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Make a rescued app easy to change, one small step at a time."
    )
    ranking = parser.add_subparsers(required=True).add_parser(
        "rank", help=run_rank.__doc__
    )
    ranking.add_argument("--app", type=Path, required=True, help="the app's code")
    ranking.set_defaults(run=run_rank)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why it stopped."""
    options = build_parser().parse_args(argv)
    try:
        print(options.run(options))
    except OSError as error:
        print(f"{error.filename}: {error.strerror}.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
