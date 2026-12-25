"""Ask for a yes to what a scan found, and know the one update that needs none.

    show REPO NUMBER                          read a finding, to show the person
    approve REPO NUMBER --version VERSION
            --message ID --from chat          when they say yes
    update REPO NUMBER --commit COMMIT        may this pull request go ahead by itself?

Exit codes: 0 done, or it may go ahead. 1 it waits for the person, and why. 2 wrong
command. 3 it couldn't be checked, so it waits too.
"""

import argparse
import os
import sys
from datetime import UTC, datetime

from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import full_commit, number
from goblin.github.repo import repo_name
from goblin.safety.quote import quote
from goblin.safety.registries import Fetch, NoAnswerError, fetch_json
from goblin.scans.approve import FindingError, approve, needs_no_yes, show
from goblin.scans.version_only import MoreThanAVersionError

DONE, WAITS, NOT_CHECKED = 0, 1, 3


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(description="Ask for a yes to what a scan found.")
    commands = parser.add_subparsers(dest="command", required=True)
    showing = commands.add_parser("show", help="read a finding, to show the person")
    approving = commands.add_parser("approve", help="make it work, after their yes")
    updating = commands.add_parser("update", help="may a pull request go ahead?")
    for command in (showing, approving, updating):
        command.add_argument("repo", type=repo_name, help="owner/name")
        command.add_argument("number", type=number)
    approving.add_argument("--version", required=True, help="as show printed it")
    approving.add_argument("--message", required=True, help="its id, or its time")
    approving.add_argument(
        "--from",
        dest="source",
        type=Source,
        required=True,
        help="where you read the yes. Only the person's own message in chat counts.",
    )
    updating.add_argument("--commit", type=full_commit, required=True)
    return parser


def run(client: Client, options: argparse.Namespace, fetch: Fetch) -> str:
    """Run one command and return what to print."""
    repo, wanted = options.repo, options.number
    if options.command == "show":
        found = show(client, repo, wanted)
        words = quote(f"{found.title}\n\n{found.body}", f"issue {wanted}").text
        return f"{words}\nVersion: {found.version}"
    if options.command == "approve":
        yes = Yes(options.message, options.source)
        work = approve(client, repo, wanted, options.version, yes)
        return f"Build #{work['number']}. #{wanted} is closed. {work['url']}"
    now = datetime.now(UTC)
    updates = needs_no_yes(client, repo, (wanted, options.commit), fetch, now)
    listed = ", ".join(f"{each.name} {each.old} to {each.new}" for each in updates)
    return f"It may go ahead. It only updates {listed}, which fixes a known warning."


def main(
    argv: list[str] | None = None, api: str = API, fetch: Fetch = fetch_json
) -> int:
    """Run one command, or say why it has to wait."""
    options = build_parser().parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return NOT_CHECKED
    try:
        print(run(Client(key, api), options, fetch))
    except MoreThanAVersionError as error:
        # The reason can repeat a name that somebody else picked.
        reason = quote(str(error), f"pull request {options.number}").text
        print(f"Wait for the person's yes.\n{reason}", file=sys.stderr)
        return WAITS
    except (ApprovalError, FindingError) as error:
        print(error, file=sys.stderr)
        return WAITS
    except (HelperError, NoAnswerError) as error:
        print(f"Not checked, so wait for the person's yes. {error}", file=sys.stderr)
        return NOT_CHECKED
    return DONE


if __name__ == "__main__":
    sys.exit(main())
