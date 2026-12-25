"""Make a rescued app easy to change, one small step at a time.

    rescue_refactor.py rank --app FOLDER
    rescue_refactor.py plan --app FOLDER
    rescue_refactor.py show --app FOLDER
    rescue_refactor.py file OWNER/REPO --app FOLDER --message ID
    rescue_refactor.py check --app FOLDER
    rescue_refactor.py report --app FOLDER [--epic E1]
    rescue_refactor.py join OWNER/REPO --app FOLDER --folder WAITING

`rank` says which files are the most tangled, change the most and hold up the most of
the app, the one to start with first. It only reads.

`plan` turns that into small issues in docs/goblin/epic.json, the worst first. For each
function it finds out which visits in tests/behavior notice when it breaks, on a copy
of the app. `show` prints the list that needs one yes, just before you show it. `file`
puts it on GitHub after that yes, once.

`check` compares a branch with the main one: whether the app does what it did, and
whether every test from before is still there. Tests may be added.

`report` compares the app as it was when a clean-up was planned with the app now, in
four numbers and one paragraph. It names each number that got worse.

`join` ends the rescue. Once every leak that the yes covers is closed and the clean-up
is done, it writes what the app does today into IDEA.md, below the person's own words.
From there, new features start at the decision sheet.

Exit codes: 0 done. 1 stopped, and why. 2 wrong command. 3 repo out of reach. 4 this
clean-up waits for the person, because it changes a test.
"""

import argparse
import os
import sys
from pathlib import Path

from file_epic import file_plan
from goblin.approvals.source import ApprovalError
from goblin.approvals.store import ask, check
from goblin.epic.data import count, read_epics
from goblin.epic.page import make_pages, pages_folder, save_pages
from goblin.epic.preview import covered, make_list, show
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_command
from goblin.github.repo import find_cause
from goblin.rescue.checks.plan import PlanError
from goblin.rescue.files import read_app
from goblin.rescue.refactor import kept, report
from goblin.rescue.refactor.plan import (
    STEP,
    find_scope,
    make_plan,
    next_epic,
    save_epic,
)
from goblin.rescue.refactor.ranking import describe, rank
from goblin.rescue.rejoin import NotFinishedError, join, refuse_unfinished
from goblin.rescue.repair.add_checks import ChecksError, find_main
from goblin.rescue.repair.behavior import BehaviorError
from goblin.rescue.repair.ledger import LedgerError
from goblin.rescue.repair.replay import CopyError
from goblin.safety.secrets import GitError
from goblin.spec.data import SpecError
from goblin.state.github_state import read_work
from interview import IdeaError, plan_file, read_idea, write_idea

WROTE = "Wrote {} for epic {}, in {}. The first one is {}."
WAITING = (
    "{} more can't fit on one list. Plan again for those when this epic is finished."
)
JOINED = (
    "The app is on the main path. Put docs/goblin/IDEA.md in a pull request. After "
    "that, new features start at the decision sheet. Show the person these lines, "
    "which come from the app as it is, and ask what's wrong in them:"
)
NO_KEY = "No GitHub key. Set GH_TOKEN first."
STOPS = (
    ApprovalError,
    BehaviorError,
    ChecksError,
    CopyError,
    GitError,
    IdeaError,
    LedgerError,
    NotFinishedError,
    PlanError,
    SpecError,
    UnicodeError,
)


class WaitsError(Exception):
    """Only the person can say whether this may go on."""

    exit_code = 4


def run_rank(_: Client, options: argparse.Namespace) -> str:
    """Say which files to clean up first, and why."""
    return describe(rank(options.app, read_app(options.app)))


def run_plan(_: Client, options: argparse.Namespace) -> str:
    """Turn the ranking into small issues, the worst first."""
    app = options.app
    before, name = next_epic(app)
    code = read_app(app)
    plan = make_plan(app, code, rank(app, code), name)
    save_epic(app, before, name, plan)
    save_pages(app, _make_all(app))
    first = plan.issues[0]["id"]
    issues = count(len(plan.issues), "issue")
    parts = [WROTE.format(issues, name, pages_folder(app), first)]
    if plan.waiting:
        parts.append(WAITING.format(count(plan.waiting, "tangled function")))
    return " ".join(parts)


def run_show(_: Client, options: argparse.Namespace) -> str:
    """Print the list that needs one yes."""
    shown = show(options.app, _make_all(options.app))
    ask(options.app, STEP, covered(options.app))
    return shown


def run_file(client: Client, options: argparse.Namespace) -> str:
    """File the issues on GitHub, once, after the yes."""
    options.folder = app = options.app
    check(app, STEP, options.message, covered(app))
    return file_plan(client, options, read_epics(app), find_scope(app))


def run_check(_: Client, options: argparse.Namespace) -> str:
    """Say whether a clean-up kept what the app does, and the tests of it."""
    found = kept.look(options.app, options.main_branch or find_main(options.app))
    said = kept.describe(found)
    if found.touched:
        raise WaitsError(said)
    if found.changes:
        raise BehaviorError(said)
    return said


def run_report(_: Client, options: argparse.Namespace) -> str:
    """Say in numbers and plain words what a clean-up changed."""
    return report.describe(report.compare(options.app, options.epic))


def run_join(client: Client, options: argparse.Namespace) -> str:
    """End the rescue, so that new features start at the decision sheet."""
    path = plan_file(options.app)
    work = read_work(client, options.repo)
    refuse_unfinished(options.app, options.folder, work)
    idea, lines = join(options.app, read_idea(path))
    write_idea(path, idea)
    return f"{JOINED}\n\n{lines}"


def _make_all(app: Path) -> dict[Path, str]:
    """Return every page about the epics, by its place in the app."""
    epics, scope = read_epics(app), find_scope(app)
    return make_pages(app, epics, scope) | make_list(app, epics, scope.spec.title)


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Make a rescued app easy to change, one small step at a time."
    )
    commands = parser.add_subparsers(required=True)
    for name, run in (("rank", run_rank), ("plan", run_plan), ("show", run_show)):
        commands.add_parser(name, help=run.__doc__).set_defaults(run=run)
    filing = add_command(commands, "file", run_file, run_file.__doc__ or "")
    filing.add_argument(
        "--message",
        required=True,
        help="the person's yes to the list, which you read in chat yourself",
    )
    joining = add_command(commands, "join", run_join, run_join.__doc__ or "")
    joining.add_argument(
        "--folder", type=Path, required=True, help="where the app's plan waits"
    )
    checking = commands.add_parser("check", help=run_check.__doc__)
    checking.add_argument(
        "--main-branch", help="the branch that people use, if git doesn't know it"
    )
    checking.set_defaults(run=run_check)
    reporting = commands.add_parser("report", help=run_report.__doc__)
    reporting.add_argument("--epic", help="the clean-up's ID, if it isn't the newest")
    reporting.set_defaults(run=run_report)
    for command in commands.choices.values():
        command.add_argument("--app", type=Path, required=True, help="the app's code")
    return parser


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it stopped."""
    options = build_parser().parse_args(argv)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if "repo" in options and not key:
        print(NO_KEY, file=sys.stderr)
        return 1
    client = Client(key or "", api)
    try:
        print(options.run(client, options))
    except HelperError as error:
        cause = find_cause(client, options.repo, error)
        print(cause, file=sys.stderr)
        return cause.exit_code
    except WaitsError as error:
        print(error, file=sys.stderr)
        return error.exit_code
    except STOPS as error:
        print(error, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"{error.filename}: {error.strerror}.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
