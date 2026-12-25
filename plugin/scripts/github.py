"""Do GitHub jobs from inside Duet, and answer in JSON.

Exit codes: 0 done, 1 GitHub failed or no key, 2 wrong command, 3 repo out of reach.
"""

import argparse
import json
import os
import sys

from goblin.github.client import API, Client, GitHubError
from goblin.github.repo import OutOfReachError, look_at_repo, repo_name


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    repo = commands.add_parser("repo", help="say whether a repo is there or empty")
    repo.add_argument("repo", type=repo_name, help="owner/name")
    return parser


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Run one command and print its answer."""
    options = build_parser().parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    try:
        answer = look_at_repo(Client(key, api), options.repo)
    except OutOfReachError as error:
        print(error, file=sys.stderr)
        return 3
    except GitHubError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
