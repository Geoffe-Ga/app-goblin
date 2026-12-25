"""Take one epic's issues from open to merged, one at a time.

    step OWNER/REPO [--epic N] [--message ID]
                                      say which step the lane is on, and what to do
    start OWNER/REPO ISSUE --folder CLONE --message ID
                                      switch to its branch, with any work on it
    save OWNER/REPO --folder CLONE    keep unfinished work safe on GitHub
    open OWNER/REPO ISSUE --title TEXT --body-file FILE
                                      open the pull request for one issue
    push OWNER/REPO --folder CLONE    check what goes out, and push the round's fixes
    park OWNER/REPO NUMBER --because tries|person --body-file FILE
                                      put it aside, so the lane is free
    hand-over OWNER/REPO EPIC --note FILE [--halfway]
                                      leave a note, and close a finished epic
    unpark OWNER/REPO ISSUE           go on with it, once the person decided
    merge OWNER/REPO NUMBER --folder CLONE --message ID
                                      merge it, if every rule of the gate agrees

It answers in JSON. The step comes from GitHub alone, so a new thread gets the same
answer as the one that stopped.

Exit codes: 0 done, 1 GitHub failed or no key, 2 wrong command, 3 repo out of reach,
4 refused, and why.
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from check_pr_text import find_problems
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_body, add_command, number, text_from
from goblin.github.repo import find_cause
from goblin.lane.checkpoint import save, start
from goblin.lane.handoff import hand_over
from goblin.lane.intake import refuse_unapproved
from goblin.lane.park import Why, park, unpark
from goblin.lane.pulls import merge_through_gate, open_for
from goblin.lane.rounds import push_round
from goblin.lane.rules import RefusedError, refuse_unbuildable
from goblin.lane.where import look


def run_step(client: Client, options: argparse.Namespace) -> Any:
    """Say where the lane is."""
    return look(client, options.repo, options.epic, options.message)


def run_start(client: Client, options: argparse.Namespace) -> Any:
    """Switch to the branch of an issue that can be built now."""
    repo, clone, issue = options.repo, options.folder, options.issue
    refuse_unbuildable(client, repo, issue)
    refuse_unapproved(client, repo, clone, issue, options.message)
    return start(client, repo, clone, issue)


def run_save(client: Client, options: argparse.Namespace) -> Any:
    """Save what's in the folder, finished or not."""
    settled = frozenset(options.settled)
    return save(client, options.repo, options.folder, settled)


def run_open(client: Client, options: argparse.Namespace) -> Any:
    """Open a pull request whose text says what changed, and how to undo it."""
    if problems := list(find_problems(options.body)):
        raise RefusedError("\n".join(problems))
    content = {"title": options.title, "body": options.body}
    return open_for(client, options.repo, options.issue, content)


def run_push(client: Client, options: argparse.Namespace) -> Any:
    """Push once, with everything that this round needs."""
    settled = frozenset(options.settled)
    return push_round(client, options.repo, options.folder, settled)


def run_park(client: Client, options: argparse.Namespace) -> Any:
    """Put a pull request aside."""
    why = options.because
    return park(client, options.repo, options.number, why, options.body)


def run_unpark(client: Client, options: argparse.Namespace) -> Any:
    """Go on with an issue that was put aside."""
    return unpark(client, options.repo, options.issue)


def run_hand_over(client: Client, options: argparse.Namespace) -> Any:
    """Leave a note for the next thread."""
    return hand_over(
        client, options.repo, options.epic, options.note, halfway=options.halfway
    )


def run_merge(client: Client, options: argparse.Namespace) -> Any:
    """Merge a pull request if the gate agrees."""
    return merge_through_gate(
        client, options.repo, options.number, options.folder, options.message
    )


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Take one epic's issues from open to merged, one at a time."
    )
    commands = parser.add_subparsers(required=True)
    stepping = add_command(commands, "step", run_step, "say which step the lane is on")
    stepping.add_argument("--epic", type=number, help="take issues from this epic only")
    starting = add_command(
        commands, "start", run_start, "switch to its branch, with any work on it"
    )
    starting.add_argument("issue", type=number, help="the issue to build")
    saving = add_command(
        commands, "save", run_save, "keep unfinished work safe on GitHub"
    )
    opening = add_command(
        commands, "open", run_open, "open the pull request for one issue"
    )
    opening.add_argument("issue", type=number, help="the issue it builds")
    opening.add_argument("--title", required=True)
    add_body(opening, required=True)
    pushing = add_command(
        commands, "push", run_push, "check what goes out, and push the round's fixes"
    )
    parking = add_command(
        commands, "park", run_park, "put it aside, so the lane is free"
    )
    parking.add_argument("number", type=number, help="the pull request's number")
    parking.add_argument(
        "--because",
        type=Why,
        required=True,
        help="tries, after too many failed rounds, or person, when they have to decide",
    )
    add_body(parking, required=True)
    unparking = add_command(
        commands, "unpark", run_unpark, "go on with it, once the person decided"
    )
    unparking.add_argument("issue", type=number, help="the issue that was put aside")
    leaving = add_command(
        commands, "hand-over", run_hand_over, "leave a note, and close a finished epic"
    )
    leaving.add_argument("epic", type=number, help="the epic this thread works on")
    leaving.add_argument(
        "--note",
        type=text_from,
        required=True,
        metavar="FILE",
        help="the draft in JSON, as handoff.py takes it, or - for standard input",
    )
    leaving.add_argument(
        "--halfway",
        action="store_true",
        help="stop before the epic is finished, and leave it open",
    )
    merging = add_command(
        commands, "merge", run_merge, "merge it, if every rule of the gate agrees"
    )
    merging.add_argument("number", type=number, help="the pull request's number")
    for command in (stepping, starting, merging):
        command.add_argument(
            "--message",
            help="the person's yes to the epic: the id of the message, which you read "
            "in chat yourself. An issue outside every epic needs none, and without it "
            "every risky change waits",
        )
    for command in (starting, saving, pushing, merging):
        command.add_argument(
            "--folder", type=Path, required=True, help="a clone of the app's repo"
        )
    for command in (saving, pushing):
        command.add_argument(
            "--settled",
            action="append",
            default=[],
            metavar="PLACE",
            help="a place that the person says is no secret, or is replaced: commit, "
            "file and line, like 1a2b3c4:app.py:3. Put it in single quotes",
        )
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
