"""Say how a person's apps are doing, and keep the list of them, in JSON.

Exit codes: 0 done, 1 GitHub failed or no key, 2 wrong command, 3 repo out of reach.
When the list can be read and an app on it can't, the answer names that app.
"""

import argparse
import json
import os
import sys

from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_command
from goblin.status.registry import add_app, read_apps
from goblin.status.report import report


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    about = "give one line for each app on the person's private list"
    show = commands.add_parser("show", help=about, description=about)
    show.set_defaults(run=lambda client, _: report(client, read_apps(client)))
    add_command(
        commands,
        "add",
        lambda client, options: add_app(client, options.repo),
        "put an app on the person's private list, and make the list if it's missing",
    )
    return parser


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Run one command and print its answer."""
    options = build_parser().parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    try:
        answer = options.run(Client(key, api), options)
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
