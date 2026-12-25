"""Learn from finished epics what the next one is likely to take.

    record OWNER/REPO EPIC   save what a finished epic took, as numbers only
    show --folder APP        say how long each size of an app's features may take

The numbers go in the person's private repo with the list of their apps. Saving the
same epic again changes nothing. APP is the app's repo, or the folder where its
planning files wait.

Exit codes: 0 done, 1 not done, and why, 2 wrong command, 3 repo out of reach.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_command, number
from goblin.github.repo import find_cause
from goblin.scope.forecast import find_pace
from goblin.scope.forecast_page import write_forecast
from goblin.scope.history import read_history, record
from goblin.spec.data import SpecError, read_spec
from goblin.status.registry import ListOutOfReachError


def run_record(client: Client, options: argparse.Namespace) -> str:
    """Save what a finished epic took."""
    try:
        return json.dumps(record(client, options.repo, options.epic), indent=2)
    except HelperError as error:
        raise find_cause(client, options.repo, error) from error


def run_show(client: Client, options: argparse.Namespace) -> str:
    """Say how long each size may take."""
    spec = read_spec(options.folder)
    unread = ""
    try:
        history = read_history(client)
    except ListOutOfReachError as error:
        # Someone's first app has no list yet, and that's no mistake.
        history, unread = (), str(error)
    page = write_forecast(options.folder, spec, find_pace(history), len(history))
    return "\n\n".join(filter(None, [page, unread]))


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Learn from finished epics what the next one is likely to take."
    )
    commands = parser.add_subparsers(required=True)
    recording = add_command(
        commands, "record", run_record, "save what a finished epic took"
    )
    recording.add_argument("epic", type=number, help="the epic's number on GitHub")
    showing = commands.add_parser("show", help="say how long each size may take")
    showing.add_argument(
        "--folder", type=Path, required=True, help="the app's repo or folder"
    )
    showing.set_defaults(run=run_show)
    return parser


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it wasn't done."""
    options = build_parser().parse_args(arguments)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    try:
        print(options.run(Client(key, api), options))
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except (SpecError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
