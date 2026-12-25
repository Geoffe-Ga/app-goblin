"""Write the report of a rescue, and stop one that promises too much.

    rescue_report.py write --folder WAITING --fixed 1=12 --fixed 2=13
    rescue_report.py check FILE

`write` takes what rescue_audit.py saved, and the pull request that closed each
leak by its number on the list. It goes to docs/goblin/RESCUE.md in the waiting
folder. `check` reads a report that was changed by hand. Exit codes: 0 done, 1 it
can't be written or it promises something, 2 wrong command.
"""

import argparse
import re
import sys
from pathlib import Path

from goblin.rescue.checks.report import (
    NO_PROMISES,
    ReportError,
    find_promises,
    write_report,
)
from goblin.state.look import PLANNING_FOLDER

CLOSED_IN = re.compile(r"(\d{1,4})=#?(\d{1,7})")
TWICE = "Number {} is there twice. Name only the pull request that closed it."


def read_fix(words: str) -> tuple[int, int]:
    """Read a leak's number and its pull request, like 1=12."""
    if match := CLOSED_IN.fullmatch(words):
        return int(match[1]), int(match[2])
    raise argparse.ArgumentTypeError(
        "write the leak's number and its pull request: 1=12"
    )


def run_write(options: argparse.Namespace) -> str:
    """Write the report, and return it.

    Raises:
        ReportError: A leak was given twice, or the report can't be written.
        OSError: A file can't be read or written.
    """
    fixed: dict[int, int] = {}
    for leak, pull in options.fixed:
        if leak in fixed:
            raise ReportError(TWICE.format(leak))
        fixed[leak] = pull
    home = options.folder / PLANNING_FOLDER
    data = (home / "audit.json").read_text(encoding="utf-8")
    report = write_report(data, fixed)
    (home / "RESCUE.md").write_text(report, encoding="utf-8")
    return report


def run_check(options: argparse.Namespace) -> str:
    """Return a yes, when a report promises nothing."""
    if promises := list(find_promises(options.file.read_text(encoding="utf-8"))):
        raise ReportError(f"{' '.join(promises)} {NO_PROMISES}")
    return "The report promises nothing that a check can't show.\n"


def build_parser() -> argparse.ArgumentParser:
    """Describe both commands."""
    parser = argparse.ArgumentParser(
        description="Say what was checked, found, fixed and not checked."
    )
    commands = parser.add_subparsers(required=True)
    writing = commands.add_parser("write", help="write the report")
    writing.add_argument(
        "--folder", type=Path, required=True, help="where the app's plan waits"
    )
    writing.add_argument(
        "--fixed",
        type=read_fix,
        action="append",
        default=[],
        metavar="NUMBER=PULL",
        help="a leak's number on the list, and the pull request that closed it",
    )
    writing.set_defaults(run=run_write)
    checking = commands.add_parser("check", help="check a report changed by hand")
    checking.add_argument("file", type=Path, help="the report")
    checking.set_defaults(run=run_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why there's no report."""
    options = build_parser().parse_args(argv)
    try:
        print(options.run(options), end="")
    except (ReportError, OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
