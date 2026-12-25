"""Take one epic's issues from open to merged, one at a time.

    step OWNER/REPO [--epic N]        say which step the lane is on, and what to do
    open OWNER/REPO ISSUE --branch NAME --title TEXT --body-file FILE
                                      open the pull request for one issue
    merge OWNER/REPO NUMBER           merge it, if every rule of the gate agrees

It answers in JSON. The step comes from GitHub alone, so a new thread gets the same
answer as the one that stopped.

Exit codes: 0 done, 1 GitHub failed or no key, 2 wrong command, 3 repo out of reach,
4 refused, and why.
"""

import argparse
import json
import os
import sys
from typing import Any

from check_pr_text import find_problems
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_body, add_command, number
from goblin.github.repo import find_cause
from goblin.lane.pulls import merge_through_gate, open_for
from goblin.lane.rules import RefusedError
from goblin.lane.where import look


def run_step(client: Client, options: argparse.Namespace) -> Any:
    """Say where the lane is."""
    return look(client, options.repo, options.epic)


def run_open(client: Client, options: argparse.Namespace) -> Any:
    """Open a pull request whose text says what changed, and how to undo it."""
    if problems := list(find_problems(options.body)):
        raise RefusedError("\n".join(problems))
    content = {"title": options.title, "body": options.body, "head": options.branch}
    return open_for(client, options.repo, options.issue, content)


def run_merge(client: Client, options: argparse.Namespace) -> Any:
    """Merge a pull request if the gate agrees."""
    return merge_through_gate(client, options.repo, options.number)


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Take one epic's issues from open to merged, one at a time."
    )
    commands = parser.add_subparsers(required=True)
    stepping = add_command(commands, "step", run_step, "say which step the lane is on")
    stepping.add_argument("--epic", type=number, help="take issues from this epic only")
    opening = add_command(
        commands, "open", run_open, "open the pull request for one issue"
    )
    opening.add_argument("issue", type=number, help="the issue it builds")
    opening.add_argument("--branch", required=True, help="a branch that's been pushed")
    opening.add_argument("--title", required=True)
    add_body(opening, required=True)
    merging = add_command(
        commands, "merge", run_merge, "merge it, if every rule of the gate agrees"
    )
    merging.add_argument("number", type=number, help="the pull request's number")
    return parser


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it stopped."""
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
