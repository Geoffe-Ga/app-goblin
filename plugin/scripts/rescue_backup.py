"""Back up a half-built app, and prove the backup before anything changes.

    rescue_backup.py make --app FOLDER --data members.csv --to kiln.zip
    rescue_backup.py prove kiln.zip

`make` keeps the code, its history and a file for each table. `prove` restores all
of it into an empty folder and compares it. No step that changes the app may start
unless `prove` ends with 0. Neither of them changes the app.

Exit codes: 0 complete, 1 not complete or not proved, and why, 2 wrong command,
3 it couldn't be done.
"""

import argparse
import sys
from pathlib import Path

from goblin.rescue.backup import BackupError, Wanted, make, name_file, prove
from goblin.rescue.backup_report import Report
from goblin.rescue.tables import UnreadableTableError

COMPLETE, NOT_COMPLETE, NOT_DONE = 0, 1, 3


def run_make(options: argparse.Namespace) -> Report:
    """Write a new backup."""
    wanted = Wanted(
        app=options.app,
        data=tuple(options.data),
        tables=tuple(options.table),
        without=tuple(options.without),
    )
    return make(wanted, options.to)


def run_prove(options: argparse.Namespace) -> Report:
    """Restore a backup and compare it."""
    return prove(options.backup)


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Back up a half-built app, and prove it. Changes nothing in it.",
        epilog="Exit codes: 0 complete, 1 not complete or not proved, "
        "3 it couldn't be done.",
    )
    commands = parser.add_subparsers(required=True)
    making = commands.add_parser("make", help="write a new backup into one file")
    making.add_argument(
        "--app", type=Path, help="the code, or left out if the builder gives none"
    )
    making.add_argument(
        "--data",
        type=name_file,
        action="append",
        default=[],
        metavar="[TABLE=]FILE",
        help="a file with one table: members.csv, or members=export.csv",
    )
    making.add_argument(
        "--table",
        action="append",
        default=[],
        help="a table that the builder shows, whether or not the code names it",
    )
    making.add_argument(
        "--without",
        action="append",
        default=[],
        metavar="TABLE",
        help="a table that the person says holds nothing worth keeping",
    )
    making.add_argument("--to", type=Path, required=True, help="the new file")
    making.set_defaults(run=run_make)
    proving = commands.add_parser("prove", help="restore a backup and compare it")
    proving.add_argument("backup", type=Path)
    proving.set_defaults(run=run_prove)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command, and say what's kept and what isn't."""
    options = build_parser().parse_args(argv)
    try:
        report: Report = options.run(options)
    except (BackupError, UnreadableTableError) as error:
        print(error, file=sys.stderr)
        return NOT_DONE
    except OSError as error:
        print(f"{error.filename}: {error.strerror}.", file=sys.stderr)
        return NOT_DONE
    print(report.text)
    return COMPLETE if report.passed else NOT_COMPLETE


if __name__ == "__main__":
    sys.exit(main())
