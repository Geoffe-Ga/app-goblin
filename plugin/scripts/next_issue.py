"""Say which issue to build next, in JSON.

    next_issue.py OWNER/REPO [--epic NUMBER]

"next" is the first open issue that somebody here agreed to and that waits for
nothing, or null, and "why" says why. "epic" is the one right around it, which can sit
inside the one that was asked for. "skipped" names each one before it that has to
wait. "not_agreed" lists open issues that nobody here agreed to, like a stranger's.

Exit codes: 0 answered, 1 GitHub failed or no key, 2 wrong command, 3 repo out of
reach.
"""

import argparse
import json
import os
import sys

from goblin.epic.picker import pick
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import number
from goblin.github.repo import find_cause, repo_name


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Print the next issue, or say what couldn't be read."""
    parser = argparse.ArgumentParser(description="Say which issue to build next.")
    parser.add_argument("repo", type=repo_name, help="owner/name")
    parser.add_argument("--epic", type=number, help="look only inside this epic")
    options = parser.parse_args(arguments)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    client = Client(key, api)
    try:
        answer = pick(client, options.repo, options.epic)
    except HelperError as error:
        cause = find_cause(client, options.repo, error)
        print(cause, file=sys.stderr)
        return cause.exit_code
    print(json.dumps(answer, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
