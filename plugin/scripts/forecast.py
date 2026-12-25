"""Learn from finished epics what the next one is likely to take.

    record OWNER/REPO EPIC   save what a finished epic took, as numbers only

The numbers go in the person's private repo with the list of their apps. Saving the
same epic again changes nothing.

Exit codes: 0 done, 1 not done, and why, 2 wrong command, 3 repo out of reach.
"""

import argparse
import json
import os
import sys
from typing import Any

from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_command, number
from goblin.github.repo import find_cause
from goblin.scope.history import record


def run_record(client: Client, options: argparse.Namespace) -> Any:
    """Save what a finished epic took."""
    return record(client, options.repo, options.epic)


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
    return parser


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it wasn't done."""
    options = build_parser().parse_args(arguments)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    client = Client(key, api)
    try:
        print(json.dumps(options.run(client, options), indent=2))
    except HelperError as error:
        cause = find_cause(client, options.repo, error)
        print(cause, file=sys.stderr)
        return cause.exit_code
    return 0


if __name__ == "__main__":
    sys.exit(main())
