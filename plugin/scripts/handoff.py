"""Leave a short note for the thread that comes next.

    write --folder APP --note FILE   check the draft and save it as HANDOFF.md

APP is a clone of the app's repo, or the folder where its plan waits. The draft
is JSON. A note that holds a key or a way to reach a person isn't saved.

Exit codes: 0 saved, 1 nothing was changed, and why, 2 wrong command.
"""

import argparse
import json
import sys
from pathlib import Path

from goblin.state.handoff import HandoffError, read_note, save_note, write_page


def build_parser() -> argparse.ArgumentParser:
    """Describe the command."""
    parser = argparse.ArgumentParser(
        description="Leave a short note for the thread that comes next."
    )
    commands = parser.add_subparsers(required=True)
    writing = commands.add_parser("write", help="check a draft and save it")
    writing.add_argument(
        "--folder", type=Path, required=True, help="the app's clone or folder"
    )
    writing.add_argument(
        "--note", type=Path, required=True, help="a JSON file with the draft"
    )
    writing.set_defaults(run=run_write)
    return parser


def run_write(options: argparse.Namespace) -> str:
    """Save the note, and return it with its place."""
    try:
        note = read_note(json.loads(options.note.read_bytes()))
    except (ValueError, RecursionError) as error:
        raise HandoffError(f"{options.note} isn't JSON.") from error
    return f"Saved in {save_note(options.folder, note)}\n\n{write_page(note)}"


def main(arguments: list[str] | None = None) -> int:
    """Run the command, or say why nothing was changed."""
    options = build_parser().parse_args(arguments)
    try:
        print(options.run(options), end="")
    except (HandoffError, OSError) as error:
        print(f"{error} Nothing was changed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
