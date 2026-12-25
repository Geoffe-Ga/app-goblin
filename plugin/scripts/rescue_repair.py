"""Close the leaks of a half-built app without breaking it for the people who use it.

    rescue_repair.py record --app FOLDER --plan plan.json --folder WAITING \
        --backup FILE.zip
    rescue_repair.py check --app FOLDER
    rescue_repair.py add-checks --app FOLDER --backup FILE.zip --app-name NAME
    rescue_repair.py plant --app FOLDER
    rescue_repair.py prove-checks OWNER/REPO --planted COMMIT --clean COMMIT
    rescue_repair.py agree --folder WAITING --yes ID --but 4
    rescue_repair.py key 1 --app FOLDER --folder WAITING --yes ID --backup FILE.zip

`record` writes what the app does today into its tests, once the backup is proved.
A hole goes into holes.json in the waiting folder, and never into the app. `check`
says what the app does differently since then. Both start a copy of the app on this
computer, with the made-up data that the plan names.

`add-checks` puts those tests and Claude's review on every change, next to whatever
the app has. `plant` adds one that has to fail, and `prove-checks` asks GitHub
whether it was caught.

`agree` keeps which leaks the person's yes covers. `key` says what comes next for a
key that leaked, and with --done STEP it checks that step and goes on. Turning the
old key off takes a yes of its own, which approvals.py keeps as old-key.

Exit codes: 0 done, or nothing changed. 1 not done, or something changed, and why.
2 wrong command.
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from goblin.approvals.source import ApprovalError
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import full_commit, number
from goblin.github.repo import repo_name
from goblin.rescue.backup import BackupError, prove
from goblin.rescue.checks.plan import PlanError
from goblin.rescue.checks.result import Leak
from goblin.rescue.files import read_app
from goblin.rescue.repair import behavior, ledger
from goblin.rescue.repair.add_checks import (
    Checks,
    ChecksError,
    add_checks,
    plant,
    prove_checks,
)
from goblin.rescue.repair.behavior import HOME, BehaviorError, Found
from goblin.rescue.repair.keys import MOVE, RETIRE, STEPS, finish, read_key
from goblin.rescue.repair.ledger import LedgerError
from goblin.rescue.repair.replay import CopyError
from goblin.safety.secrets import GitError
from goblin.state.look import PLANNING_FOLDER
from install_review import CannotInstallError, Settings, install

HOLES = "holes.json"
INSIDE = (
    "Keep the waiting folder outside the app's folder. What goes in there says where "
    "the holes are, and the app's repo may be public."
)
SAME = "The app does what it did before."
DIFFERENT = "The app does something else than before:"
REVIEWER = "The reviewer's files, which work once they're on the main branch:"
NO_REVIEWER = "The reviewer wasn't added, and nothing of it was written: {}."
YES = "the message that said yes to the list, which you read in chat"
NEEDS_BOTH = (
    "Give the person's yes to the list with --yes, and the backup with --backup."
)
NO_KEY = "No GitHub key. Set GH_TOKEN first."


class NotReadyError(Exception):
    """The app can't be changed yet. The message says why."""


STOPS = (
    ApprovalError,
    BackupError,
    BehaviorError,
    ChecksError,
    CopyError,
    GitError,
    HelperError,
    LedgerError,
    NotReadyError,
    PlanError,
    OSError,
    UnicodeError,
)


def prove_backup(backup: Path) -> None:
    """Stop unless the backup is whole today.

    Raises:
        NotReadyError: It isn't, so nothing in the app may change.
        BackupError: It's damaged, or no backup at all.
    """
    if not (report := prove(backup)).passed:
        raise NotReadyError(report.text)


def run_record(options: argparse.Namespace) -> str:
    """Write down what the app does today, and what it shouldn't do."""
    if options.folder.resolve().is_relative_to(options.app.resolve()):
        raise NotReadyError(INSIDE)
    prove_backup(options.backup)
    found = behavior.record(options.app, options.plan.read_text(encoding="utf-8"))
    home = options.folder / PLANNING_FOLDER
    home.mkdir(parents=True, exist_ok=True)
    holes = [
        {"who": hole.who, "request": str(hole.request), "what": what}
        for hole, what in found.holes.items()
    ]
    (home / HOLES).write_text(json.dumps(holes, indent=2) + "\n", encoding="utf-8")
    return describe(found)


def describe(found: Found) -> str:
    """Say what was written down, and what wasn't."""
    lines = [f"What the app does today is in {HOME}, and it can be checked any time."]
    if found.holes:
        lines += [
            "",
            f"These are holes, so they're in {HOLES} and not in the app:",
            *(f"- {hole}" for hole in found.holes),
        ]
    if found.unsure:
        lines += ["", "Not settled:", *(f"- {words}" for words in found.unsure)]
    return "\n".join(lines)


def run_check(options: argparse.Namespace) -> str:
    """Say whether the app still does what it did."""
    if changes := behavior.check(options.app):
        raise NotReadyError("\n- ".join([DIFFERENT, *changes]))
    return SAME


def run_add_checks(options: argparse.Namespace) -> str:
    """Put the checks and the reviewer next to what the app has."""
    checks = Checks(
        app_name=options.app_name,
        main_branch=options.main_branch,
        python=options.python,
        install=tuple(options.install),
        run=tuple(options.also),
    )
    prove_backup(options.backup)
    name, title = add_checks(options.app, checks)
    try:
        review = Settings(options.app_name, title, options.main_branch)
        written = install(options.app, review)
    except CannotInstallError as error:
        return f"The checks are in {name}.\n{NO_REVIEWER.format(error)}"
    return "\n".join([f"The checks are in {name}.", REVIEWER, *written])


def run_plant(options: argparse.Namespace) -> str:
    """Plant a check that has to fail."""
    return plant(options.app, options.main_branch)


def run_prove_checks(options: argparse.Namespace) -> str:
    """Ask GitHub whether the planted check was caught."""
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        raise NotReadyError(NO_KEY)
    client = Client(key, options.api)
    return prove_checks(client, options.repo, options.planted, options.clean)


def run_agree(options: argparse.Namespace) -> str:
    """Keep which leaks the person's yes covers."""
    return ledger.agree(options.folder, options.yes, options.but)


def run_key(options: argparse.Namespace) -> str:
    """Say what comes next for a key, once the step before it is done."""
    known = ledger.read_repair(options.folder, options.number)
    said = {name: getattr(options, name) for name in ("misused", "unused", "phones")}
    known |= {name: answer for name, answer in said.items() if answer is not None}
    leak = find_key(options, known)
    key = read_key(options.number, leak, read_app(options.app), known)
    if options.done:
        page = key.page()
        key = finish(key, options.done, options.app, options.message)
        if options.done == MOVE:
            run_check(options)
        if options.done == RETIRE:
            ledger.check_old_key(options.folder, key.number, page, options.message)
            known[ledger.TURNED_OFF] = options.message
        known[ledger.DONE] = [*key.done]
    ledger.write_repair(options.folder, options.number, known)
    if key.next == RETIRE:
        ledger.show_old_key(options.folder, key.number, key.page())
    return key.describe()


def find_key(options: argparse.Namespace, known: dict[str, Any]) -> Leak:
    """Return the key on the list, once it may be worked on.

    Raises:
        ApprovalError: The yes to the list doesn't count.
        LedgerError: The yes doesn't cover this key.
        NotReadyError: The yes or the backup is missing.
    """
    if known.get("misused") and RETIRE not in known.get(ledger.DONE, []):
        # Turning it off can't wait for the whole list, or for a backup. It has a yes
        # of its own, and every step after it needs both again.
        return ledger.find_leak(options.folder, options.number)
    if not (options.yes and options.backup):
        raise NotReadyError(NEEDS_BOTH)
    leak = ledger.find_agreed(options.folder, options.number, options.yes)
    prove_backup(options.backup)
    return leak


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Close the leaks of a half-built app without breaking it."
    )
    commands = parser.add_subparsers(required=True)
    recording = commands.add_parser("record", help="write down what the app does")
    recording.add_argument("--plan", type=Path, required=True, help="what to try")
    recording.add_argument(
        "--folder", type=Path, required=True, help="where the app's plan waits"
    )
    recording.set_defaults(run=run_record)
    checking = commands.add_parser("check", help="say what the app does differently")
    checking.set_defaults(run=run_check)
    adding = commands.add_parser("add-checks", help="check and review every change")
    adding.add_argument("--app-name", required=True, help="what the app is called")
    adding.add_argument("--python", default="3.13", help="the version that it needs")
    adding.add_argument(
        "--install",
        action="append",
        default=[],
        metavar="COMMAND",
        help="what a fresh computer needs first, like npm ci",
    )
    adding.add_argument(
        "--also",
        action="append",
        default=[],
        metavar="COMMAND",
        help="a check that the app has already, like npm test",
    )
    adding.set_defaults(run=run_add_checks)
    planting = commands.add_parser("plant", help="add a check that has to fail")
    planting.set_defaults(run=run_plant)
    agreeing = commands.add_parser("agree", help="keep which leaks the yes covers")
    agreeing.add_argument("--yes", required=True, metavar="ID", help=YES)
    agreeing.add_argument(
        "--but",
        type=number,
        action="append",
        default=[],
        metavar="NUMBER",
        help="a number that the person left out",
    )
    agreeing.set_defaults(run=run_agree)
    replacing = commands.add_parser("key", help="replace a key in the right order")
    replacing.add_argument("number", type=number, help="its number on the list")
    replacing.add_argument("--yes", metavar="ID", help=YES)
    replacing.add_argument("--backup", type=Path, help="it gets proved first")
    replacing.add_argument("--done", choices=STEPS, help="the step that's finished")
    replacing.add_argument(
        "--message", metavar="ID", help="their answer about turning the old key off"
    )
    replacing.add_argument(
        "--misused",
        action=argparse.BooleanOptionalAction,
        help="someone is misusing it right now",
    )
    replacing.add_argument(
        "--unused",
        action=argparse.BooleanOptionalAction,
        help="the person says nothing uses it any more",
    )
    replacing.add_argument(
        "--phones",
        action=argparse.BooleanOptionalAction,
        help="whether people have a phone app of it",
    )
    replacing.set_defaults(run=run_key)
    for command in (agreeing, replacing):
        command.add_argument(
            "--folder", type=Path, required=True, help="where the app's plan waits"
        )
    for command in (recording, checking, adding, planting, replacing):
        command.add_argument("--app", type=Path, required=True, help="the app's code")
    for command in (recording, adding):
        command.add_argument(
            "--backup", type=Path, required=True, help="it gets proved first"
        )
    for command in (adding, planting):
        command.add_argument(
            "--main-branch", default="main", help="the branch that people use"
        )
    proving = commands.add_parser("prove-checks", help="ask GitHub what it stopped")
    proving.add_argument("repo", type=repo_name, help="owner/name")
    proving.add_argument(
        "--planted", type=full_commit, required=True, help="the commit that must fail"
    )
    proving.add_argument(
        "--clean", type=full_commit, required=True, help="the commit before it"
    )
    proving.set_defaults(run=run_prove_checks)
    return parser


def main(argv: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it stopped."""
    options = build_parser().parse_args(argv, argparse.Namespace(api=api))
    try:
        print(options.run(options))
    except STOPS as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
