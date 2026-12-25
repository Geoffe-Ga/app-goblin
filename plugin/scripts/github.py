"""Do GitHub jobs from inside Duet, and answer in JSON.

Exit codes: 0 done, 1 GitHub failed or no key, 2 wrong command, 3 repo out of reach.
"""

import argparse
import json
import os
import sys

from goblin.github.checks import add_check_commands
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_command
from goblin.github.issues import add_issue_commands, add_label_commands
from goblin.github.merge import add_merge_command
from goblin.github.pulls import add_pull_commands
from goblin.github.repo import find_cause, look_at_repo
from goblin.github.subissues import add_epic_commands


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    add_command(
        commands,
        "repo",
        lambda client, options: look_at_repo(client, options.repo),
        "say whether a repo is there or empty",
    )
    add_issue_commands(commands.add_parser("issue", help="work on issues"))
    add_epic_commands(commands.add_parser("epic", help="link issues to an epic"))
    add_label_commands(commands.add_parser("label", help="work on labels"))
    add_pull_commands(commands.add_parser("pull", help="work on pull requests"))
    add_merge_command(commands)
    add_check_commands(commands.add_parser("check", help="read checks and logs"))
    return parser


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Run one command and print its answer."""
    options = build_parser().parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    client = Client(key, api)
    try:
        answer = options.run(client, options)
    except HelperError as error:
        cause = find_cause(client, options.repo, error)
        print(cause, file=sys.stderr)
        return cause.exit_code
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
