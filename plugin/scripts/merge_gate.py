"""Say whether a pull request is safe to merge, and why, in JSON.

This never merges. It only looks, unless it's asked to file what the review suggests.

Exit codes: 0 safe, 1 GitHub failed or no key, 2 wrong command,
3 repo out of reach, 4 not safe.
"""

import argparse
import json
import os
import sys

from goblin.gate.decide import decide, find_pull
from goblin.gate.protection import look_at_protection
from goblin.gate.verdict_rule import file_suggestions
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import number
from goblin.github.repo import find_cause, repo_name

SAFE, NOT_SAFE = 0, 4


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Print the answer about one pull request."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=repo_name, help="owner/name")
    parser.add_argument("number", type=number, help="the pull request's number")
    parser.add_argument(
        "--message",
        help="the person's yes to the epic: the id of the message you read in chat. "
        "Without it, every risky change waits",
    )
    parser.add_argument(
        "--file-comments",
        action="store_true",
        help="first file each thing the review suggests as an issue, once",
    )
    options = parser.parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    client = Client(key, api)
    try:
        if options.file_comments:
            pull = find_pull(client, options.repo, options.number)
            for filed in file_suggestions(client, pull):
                print(f"Filed #{filed}.", file=sys.stderr)
        answer = decide(client, options.repo, options.number, message=options.message)
        answer["github"] = look_at_protection(client, options.repo)
    except HelperError as error:
        cause = find_cause(client, options.repo, error)
        print(cause, file=sys.stderr)
        return cause.exit_code
    print(json.dumps(answer, indent=2))
    return SAFE if answer["safe"] else NOT_SAFE


if __name__ == "__main__":
    sys.exit(main())
