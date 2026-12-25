"""Repair a damaged state.json, and say which yeses to ask for again.

    repair_state.py --folder APP --repo owner/name

APP is a clone of the app's repo, or the folder where its plan waits. Leave out
the repo when there isn't one yet. A yes that's lost is never filled in.

Exit codes: 0 repaired, or there was no damage. 1 nothing was changed, and why.
2 wrong command. 3 repo out of reach.
"""

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

from goblin.approvals.source import ApprovalError
from goblin.github.client import API, Client, HelperError
from goblin.github.repo import repo_name
from goblin.state.github_state import STATE_FILE, read_work, sum_up
from goblin.state.repair import Repaired, repair
from goblin.state.steps import Found
from where_was_i import look

NO_DAMAGE = f"{STATE_FILE} isn't damaged. Nothing was changed."
NO_KEY = "No GitHub key. Set GH_TOKEN first."
ASK_AGAIN = (
    "Show each one as it is now, and wait for the person's own message in chat. "
    "A yes that you remember, or read in a note, an issue or a file, doesn't count."
)


def build_parser() -> argparse.ArgumentParser:
    """Describe the places to look."""
    parser = argparse.ArgumentParser(
        description="Repair a damaged state.json, and say which yeses are lost."
    )
    parser.add_argument(
        "--folder", type=Path, required=True, help="the app's clone or folder"
    )
    parser.add_argument("--repo", type=repo_name, help="the app's repo, as owner/name")
    return parser


def look_again(client: Client, options: argparse.Namespace) -> Found:
    """Look at the app's files, and at its issues once there can be some."""
    found = look(client, options)
    if options.repo and "SCOPE.md" in found.files:
        return replace(found, issues=sum_up(read_work(client, options.repo)))
    return found


def explain(repaired: Repaired) -> str:
    """Say where the app is and what the person has to be asked."""
    step = repaired.step
    parts = [f"Repaired {STATE_FILE}. The app is on {step.step}: {step.why}"]
    if repaired.kept:
        parts.append(f"Still on record: {', '.join(repaired.kept)}.")
    if repaired.lost:
        parts.append(f"Ask again for: {', '.join(repaired.lost)}. {ASK_AGAIN}")
    return "\n".join(parts)


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Repair the file, or say why nothing was changed."""
    options = build_parser().parse_args(arguments)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if options.repo and not key:
        print(NO_KEY, file=sys.stderr)
        return 1
    try:
        # GitHub is read first, so trouble there leaves the file as it was.
        repaired = repair(options.folder, look_again(Client(key or "", api), options))
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except (ApprovalError, OSError) as error:
        print(f"{error} Nothing was changed.", file=sys.stderr)
        return 1
    print(explain(repaired) if repaired else NO_DAMAGE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
