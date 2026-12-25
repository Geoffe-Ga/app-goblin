"""Learn from finished epics what the next one is likely to take.

    record OWNER/REPO EPIC   save what a finished epic took, as numbers only
    show --folder APP        say what each size of an app's features may take and cost
    add --folder APP --sheet FILE   put that in the scope slider's input

The numbers go in the person's private repo with the list of their apps. Saving the
same epic again changes nothing. It takes one request to GitHub for each hundred pull
requests in the repo, and two or three for each one in the epic, out of the thousands
that GitHub allows an hour. APP is the app's repo, or the folder where its
planning files wait.

Exit codes: 0 done, 1 not done, and why, 2 wrong command, 3 repo out of reach.
"""

import argparse
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from cost_note import COSTS, CostError, Note, find_old, read_notes
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_command, number
from goblin.github.repo import find_cause
from goblin.scope.costs import ADDS, Price, Prices, read_price
from goblin.scope.forecast import find_pace
from goblin.scope.forecast_page import Basis, write_forecast
from goblin.scope.forecast_sheet import add_forecast
from goblin.scope.history import read_history, record
from goblin.spec.data import SpecError, read_spec
from goblin.spec.uses import HOSTING, USES
from goblin.status.registry import ListOutOfReachError


def run_record(client: Client, options: argparse.Namespace) -> str:
    """Save what a finished epic took."""
    try:
        return json.dumps(record(client, options.repo, options.epic), indent=2)
    except HelperError as error:
        raise find_cause(client, options.repo, error) from error


def run_show(client: Client, options: argparse.Namespace) -> str:
    """Say how long each size may take, and what it adds to the bill."""
    basis, unread = find_basis(client)
    page = write_forecast(options.folder, read_spec(options.folder), basis)
    return "\n\n".join(filter(None, [page, unread]))


def run_add(client: Client, options: argparse.Namespace) -> str:
    """Let the slider's page show the same."""
    basis, unread = find_basis(client)
    add_forecast(options.sheet, read_spec(options.folder), basis)
    said = f"Added to {options.sheet}. Give it to the scope slider's build.py."
    return "\n\n".join(filter(None, [said, unread]))


def find_basis(client: Client) -> tuple[Basis, str]:
    """Return what a forecast goes by, and why the history wasn't read, if it wasn't."""
    unread = ""
    try:
        history = read_history(client)
    except ListOutOfReachError as error:
        # Someone's first app has no list yet, and that's no mistake.
        history, unread = (), str(error)
    prices, no_prices = find_prices(datetime.now(UTC).date())
    return Basis(find_pace(history), len(history), prices, no_prices), unread


def find_prices(today: date, costs: Path = COSTS) -> tuple[Prices | None, str]:
    """Return the price of each thing an app runs on, or None and the reason."""
    notes = read_notes(costs.read_text(encoding="utf-8"))
    try:
        needed = {step: notes[step] for step in (HOSTING, *USES)}
    except KeyError as error:
        raise CostError(f"costs.md has no note about {error}.") from error
    if old := [each for note in needed.values() for each in find_old(note, today)]:
        return None, "\n".join(["There's no forecast of the costs.", *old])
    return {step: _read_price(note) for step, note in needed.items()}, ""


def _read_price(note: Note) -> Price:
    """Return what a note says about each month."""
    # costs.md puts the page with the price itself first.
    source = f"{note.sources[0].address} ({note.sources[0].day})"
    return read_price(note.name, note.parts.get(ADDS, ""), source)


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Learn from finished epics what the next one is likely to take."
    )
    commands = parser.add_subparsers(required=True)
    recording = add_command(
        commands, "record", run_record, "save what a finished epic took"
    )
    recording.add_argument("epic", type=number, help="the epic's number on GitHub")
    showing = commands.add_parser("show", help="say what each size may take")
    showing.set_defaults(run=run_show)
    adding = commands.add_parser("add", help="put it in the scope slider's input")
    adding.add_argument(
        "--sheet", type=Path, required=True, help="the file that spec.py slider made"
    )
    adding.set_defaults(run=run_add)
    for command in (showing, adding):
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's repo or folder"
        )
    return parser


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it wasn't done."""
    options = build_parser().parse_args(arguments)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    try:
        print(options.run(Client(key, api), options))
    except HelperError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except (SpecError, CostError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
