"""Tie each yes to the message that gave it and the version it covered.

    ask STEP --folder APP                             just before you show it
    record STEP --folder APP --message ID --from chat  when the person says yes
    check STEP --folder APP --message ID              before you build on it

Exit codes: 0 done, or the yes still counts. 1 there's no yes to go by, and why.
2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.approvals.store import COVERS, ask, check, record
from goblin.decide.defaults import load_defaults
from goblin.decide.sheet import DecisionsError
from goblin.state.look import PLANNING_FOLDER, WAITS

OWN_COMMAND = (
    "Nothing was recorded. Store this yes with `interview.py yes`, and the same "
    "--message and --from. It opens the next step too, and this command doesn't."
)

OWN_CHOICES = (
    "Their yes covers the choices you made by yourself too, and no sheet has them. So "
    "put each one in that message:"
)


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
    recording.add_argument(
        "--from",
        dest="source",
        type=Source,
        required=True,
        help="where you read the yes: chat, issue, comment, file, page or agent. "
        "Only the person's own message in chat counts.",
    )
    checking.add_argument(
        "--message", help="the person's message, which you read in chat yourself"
    )
    return parser


def leave_open_answers(app: Path, step: str) -> None:
    """Refuse a yes to answers that would stay marked as waiting for one.

    Raises:
        ApprovalError: The interview's own command has to store it.
        OSError: The idea can't be read.
    """
    idea = app / PLANNING_FOLDER / "IDEA.md"
    if step != "interview" or not idea.is_file():
        return
    if WAITS.search(idea.read_text(encoding="utf-8", errors="replace")):
        raise ApprovalError(OWN_COMMAND)


def say_own_choices(app: Path, step: str) -> list[str]:
    """Return the choices that go beside a sheet, which has no card for them.

    Raises:
        DecisionsError: The list of them is damaged.
        OSError: It can't be read.
    """
    if step != "decisions" or not (chosen := load_defaults(app)):
        return []
    lines = (f"- {each.title}: {each.choice} {each.reason}" for each in chosen)
    return [OWN_CHOICES, *lines]


def run(options: argparse.Namespace) -> str:
    """Run one command and return what to print."""
    step = options.step
    if options.command == "ask":
        # Read first: a page counts as shown only when all of it can be.
        own = say_own_choices(options.folder, step)
        files = ask(options.folder, step, options.files)
        said = f"Show the person this version of {', '.join(files)}. Then wait."
        return "\n".join([said, *own])
    if options.command == "record":
        leave_open_answers(options.folder, step)
        yes = Yes(options.message, options.source)
        files = record(options.folder, step, yes)
    else:
        files = check(options.folder, step, options.message, options.files)
    return f"The {step} yes covers this version of {', '.join(files)}."


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why there's no yes to go by."""
    options = build_parser().parse_args(argv)
    try:
        print(run(options))
    except (ApprovalError, DecisionsError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
