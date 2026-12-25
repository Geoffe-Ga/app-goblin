"""Tie each yes to the message that gave it and the version it covered.

    ask STEP --folder APP [--file NAME]     just before you show it
    record STEP --folder APP --message ID   when the person says yes in chat
    check STEP --folder APP [--file NAME]   before you build on it

Exit codes: 0 done, or the yes still counts. 1 there's no yes to go by, and why.
2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.approvals.store import COVERS, ApprovalError, ask, check, record


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Tie each yes to its message and to the version it covered."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    asking = commands.add_parser("ask", help="note what the person is about to see")
    recording = commands.add_parser("record", help="store which message said yes")
    checking = commands.add_parser("check", help="say whether a yes still counts")
    for command in (asking, recording, checking):
        command.add_argument("step", choices=COVERS)
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's folder, or its clone"
        )
    for command in (asking, checking):
        command.add_argument(
            "--file",
            dest="files",
            action="append",
            default=[],
            help="one more file it covers, named from docs/goblin",
        )
    recording.add_argument("--message", required=True, help="its id, or its time")
    return parser


def run(options: argparse.Namespace) -> str:
    """Run one command and return what to print."""
    step = options.step
    if options.command == "ask":
        files = ask(options.folder, step, options.files)
        return f"Show the person this version of {', '.join(files)}. Then wait."
    if options.command == "record":
        files = record(options.folder, step, options.message)
        return f"The {step} yes covers this version of {', '.join(files)}."
    message = check(options.folder, step, options.files)
    return (
        f"The {step} yes is message {message}, and nothing it covers has changed. "
        "This only points to it. Go by the message itself."
    )


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why there's no yes to go by."""
    options = build_parser().parse_args(argv)
    try:
        print(run(options))
    except (ApprovalError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
