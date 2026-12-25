"""Say how a person's apps are doing, and keep the list of them, in JSON.

Exit codes: 0 done, 1 GitHub failed, no key or no yes to go by, 2 wrong command,
3 repo out of reach.
When the list can be read and an app on it can't, the answer names that app.
"""

import argparse
import json
import os
import sys
from collections.abc import Callable
from typing import Any

from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import Run, add_command
from goblin.status.act import approve, list_waiting
from goblin.status.pause import pause, start
from goblin.status.registry import add_app, read_apps
from goblin.status.report import report


def _on_repo(job: Callable[[Client, str], Any]) -> Run:
    """Turn a job on one repo into a command."""
    return lambda client, options: job(client, options.repo)


def take_yes(client: Client, options: argparse.Namespace) -> dict[str, str]:
    """Store the person's yes, if it can only mean one thing."""
    yes = Yes(options.message, options.source)
    others = () if options.named else read_apps(client)
    return {"done": approve(client, options.code, yes, others)}


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    about = "give one line for each app on the person's private list"
    show = commands.add_parser("show", help=about, description=about)
    show.set_defaults(run=lambda client, _: report(client, read_apps(client)))
    about = "list what waits for a yes in each app"
    waiting = commands.add_parser("waiting", help=about, description=about)
    waiting.set_defaults(run=lambda client, _: list_waiting(client, read_apps(client)))

    about = "store the person's yes to one thing that waited"
    saying = commands.add_parser("yes", help=about, description=about)
    saying.set_defaults(run=take_yes)
    saying.add_argument("code", help="what they were shown, as 'waiting' named it")
    saying.add_argument("--message", required=True, help="its id, or its time")
    saying.add_argument(
        "--from",
        dest="source",
        type=Source,
        required=True,
        help="where you read the yes. Only the person's own message in chat counts.",
    )
    saying.add_argument(
        "--named", action="store_true", help="their message says which one they mean"
    )

    add_command(
        commands,
        "add",
        lambda client, options: add_app(client, options.repo),
        "put an app on the person's private list, and make the list if it's missing",
    )
    for name, run, about in (
        ("pause", pause, "start nothing new in an app, and keep what's open"),
        ("start", start, "carry on with an app that was paused"),
    ):
        add_command(commands, name, _on_repo(run), about)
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
    except ApprovalError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
