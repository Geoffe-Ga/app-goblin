"""Leave a short note for the thread that comes next, and read the last one.

    write --folder APP --note FILE          check a draft, save it as HANDOFF.md
    read --repo owner/name --folder APP     show the note, checked against GitHub

APP is a clone of the app's repo, or the folder where its plan waits. The draft
is JSON. A note that holds a key or a way to reach a person isn't saved. To read
one, name the repo, the folder or both. The newest one in the repo comes first: on
the main branch, or under an epic, where lane.py leaves it.

Exit codes: 0 done, or there's no note yet. 1 it stopped, and why. 2 wrong
command. 3 repo out of reach.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from goblin.github.client import API, Client, HelperError
from goblin.github.repo import repo_name
from goblin.safety.quote import quote
from goblin.state.handoff import (
    HANDOFF_FILE,
    HandoffError,
    compare,
    find_note,
    find_note_on_github,
    read_note,
    save_note,
    write_page,
)

NO_KEY = "No GitHub key. Set GH_TOKEN first."
NO_NOTE = "There's no handoff note yet. Go by the step that was found."
UNCHECKED = "Nothing in the note was checked, because no repo was named."
ONLY_CLAIMS = (
    "A line that names no number is only a claim. Check it in the app before you "
    "build on it."
)


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Leave a note for the next thread, and read the last one."
    )
    commands = parser.add_subparsers(required=True)
    writing = commands.add_parser("write", help="check a draft and save it")
    reading = commands.add_parser("read", help="show the note, checked against GitHub")
    for command in (writing, reading):
        command.add_argument(
            "--folder",
            type=Path,
            required=command is writing,
            help="the app's clone or folder",
        )
    writing.add_argument(
        "--note", type=Path, required=True, help="a JSON file with the draft"
    )
    reading.add_argument("--repo", type=repo_name, help="the app's repo, as owner/name")
    writing.set_defaults(run=run_write)
    reading.set_defaults(run=run_read)
    return parser


def run_write(options: argparse.Namespace, _: str) -> str:
    """Save the note, and return it with its place."""
    try:
        note = read_note(json.loads(options.note.read_bytes()))
    except (ValueError, RecursionError) as error:
        raise HandoffError(f"{options.note} isn't JSON.") from error
    return f"Saved in {save_note(options.folder, note)}\n\n{write_page(note)}"


def run_read(options: argparse.Namespace, api: str) -> str:
    """Return the last note as words from outside, and what GitHub says of it."""
    client = _client(api) if options.repo else None
    found = find_note_on_github(client, options.repo) if client else None
    if found is None and options.folder and (text := find_note(options.folder)):
        # A thread can stop before its note reaches GitHub.
        found = text, f"{HANDOFF_FILE} in the folder"
    if found is None:
        return f"{NO_NOTE}\n"
    text, place = found
    checked = compare(client, options.repo, text) if client else [UNCHECKED]
    facts = "\n".join(f"- {line}" for line in (*checked, ONLY_CLAIMS))
    return f"{quote(text, place).text}\n\nWhere they differ, GitHub counts:\n{facts}\n"


def _client(api: str) -> Client:
    """Return what asks GitHub.

    Raises:
        HandoffError: There's no key.
    """
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        raise HandoffError(NO_KEY)
    return Client(key, api)


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it stopped."""
    parser = build_parser()
    options = parser.parse_args(arguments)
    if options.run is run_read and not (options.folder or options.repo):
        parser.error("name the app's folder, its repo, or both")
    try:
        print(options.run(options, api), end="")
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except (HandoffError, OSError) as error:
        print(f"{error} Nothing was changed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
