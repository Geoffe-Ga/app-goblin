"""Close the leaks of a half-built app without breaking it for the people who use it.

    rescue_repair.py record --app FOLDER --plan plan.json --folder WAITING \
        --backup FILE.zip
    rescue_repair.py check --app FOLDER
    rescue_repair.py add-checks --app FOLDER --backup FILE.zip --app-name NAME
    rescue_repair.py plant --app FOLDER
    rescue_repair.py prove-checks OWNER/REPO --planted COMMIT --clean COMMIT
    rescue_repair.py agree --folder WAITING --yes ID --but 4
    rescue_repair.py key 1 --app FOLDER --folder WAITING --yes ID --backup FILE.zip
    rescue_repair.py begin 2 --app FOLDER --folder WAITING --yes ID --backup FILE.zip
    rescue_repair.py finish 2 --app FOLDER --folder WAITING --yes ID --plan plan.json
    rescue_repair.py drop 2 --folder WAITING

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

`begin` says how to close any other leak, just before its change. `finish` runs the
check that found it again, and says how to undo the change. `drop` gives up on one.

Exit codes: 0 done, or nothing changed. 1 not done, or something changed, and why.
2 wrong command.
"""

import argparse
import os
import sys
from collections.abc import Callable, Iterable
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
from goblin.rescue.repair import behavior, closing, ledger
from goblin.rescue.repair.add_checks import (
    NAME,
    Checks,
    ChecksError,
    add_checks,
    find_main,
    plant,
    prove_checks,
)
from goblin.rescue.repair.behavior import HOLES, HOME, BehaviorError, Found, save_holes
from goblin.rescue.repair.closing import DOORS, Job
from goblin.rescue.repair.keys import (
    MOVE,
    RETIRE,
    STEPS,
    Replacing,
    finish,
    read_key,
    refuse_in_use,
)
from goblin.rescue.repair.ledger import LedgerError
from goblin.rescue.repair.replay import CopyError
from goblin.safety.registries import Fetch, fetch_json
from goblin.safety.secrets import GitError
from install_review import CannotInstallError, Settings, install

INSIDE = (
    "Keep the waiting folder outside the app's folder. What goes in there says where "
    "the holes are, and the app's repo may be public."
)
SAME = "The app does what it did before."
DIFFERENT = "The app does something else than before:"
ADDED = 'The checks are in {}. GitHub calls them "{}".'
REVIEWER = "The reviewer's files, which work once they're on the main branch:"
NO_REVIEWER = "The reviewer wasn't added, and nothing of it was written: {}."
NEEDS_BOTH = (
    "Give the person's yes to the list with --yes, and the backup with --backup."
)
NEEDS_PLAN = "Give the plan with --plan. This leak was found by trying the app."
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
    save_holes(options.folder, found)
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
        main_branch=options.main_branch or find_main(options.app),
        python=options.python,
        install=tuple(options.install),
        run=tuple(options.also),
    )
    prove_backup(options.backup)
    name, title = add_checks(options.app, checks)
    try:
        review = Settings(options.app_name, title, checks.main_branch)
        written = install(options.app, review)
    except CannotInstallError as error:
        written = [NO_REVIEWER.format(error)]
    else:
        written.insert(0, REVIEWER)
    return "\n".join([ADDED.format(name, title), *written])


def run_plant(options: argparse.Namespace) -> str:
    """Plant a check that has to fail."""
    return plant(options.app, options.main_branch or find_main(options.app))


def run_prove_checks(options: argparse.Namespace) -> str:
    """Ask GitHub whether the planted check was caught."""
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        raise NotReadyError(NO_KEY)
    client = Client(key, options.api)
    return prove_checks(
        client, options.repo, options.title, options.planted, options.clean
    )


def run_agree(options: argparse.Namespace) -> str:
    """Keep which leaks the person's yes covers."""
    return ledger.agree(options.folder, options.yes, options.but)


def run_key(options: argparse.Namespace) -> str:
    """Say what comes next for a key, once the step before it is done."""
    known = ledger.read_repair(options.folder, options.number)
    said = {name: getattr(options, name) for name in ("misused", "unused", "phones")}
    known |= {name: answer for name, answer in said.items() if answer is not None}
    leak = find_key(options, known)
    app = read_app(options.app)
    key = read_key(options.number, leak, app, known)
    refuse_in_use(key, app, options.app)
    if options.done:
        key = finish_step(options, key, known)
    ledger.write_repair(options.folder, options.number, known)
    if key.next == RETIRE:
        ledger.show_old_key(options.folder, key.number, key.page())
    return key.describe()


def finish_step(
    options: argparse.Namespace, key: Replacing, known: dict[str, Any]
) -> Replacing:
    """Check the step that was done, and note it."""
    after = finish(key, options.done, options.app, options.message)
    if options.done == MOVE:
        run_check(options)
    if options.done == RETIRE:
        words = key.page()
        ledger.check_old_key(options.folder, key.number, words, options.message)
        known[ledger.TURNED_OFF] = options.message
    known[ledger.DONE] = [*after.done]
    return after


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


def run_begin(options: argparse.Namespace) -> str:
    """Say how to close a leak, once everything is ready for the change."""
    leak = ledger.find_agreed(options.folder, options.number, options.yes)
    prove_backup(options.backup)
    job = Job(options.app, options.folder, options.number)
    return closing.begin(job, leak, options.main_branch or find_main(options.app))


def run_finish(options: argparse.Namespace) -> str:
    """Say whether a leak is closed, and how to undo the change."""
    leak = ledger.find_agreed(options.folder, options.number, options.yes)
    if leak.kind in DOORS and not options.plan:
        raise NotReadyError(NEEDS_PLAN)
    plan = options.plan.read_text(encoding="utf-8") if options.plan else ""
    job = Job(options.app, options.folder, options.number, plan, options.undo)
    return closing.finish(job, leak, options.fetch)


def run_drop(options: argparse.Namespace) -> str:
    """Give up on a leak for now."""
    return closing.drop(options.folder, options.number)


# What each option means, wherever it's used.
OPTIONS: dict[str, dict[str, Any]] = {
    "--app": {"type": Path, "help": "the app's code"},
    "--folder": {"type": Path, "help": "where the app's plan waits"},
    "--backup": {"type": Path, "help": "the backup, which gets proved first"},
    "--plan": {"type": Path, "help": "what to try on a copy of the app, as JSON"},
    "--yes": {
        "metavar": "ID",
        "help": "the message that said yes to the list, which you read in chat",
    },
    "--main-branch": {"help": "the branch that people use, if git doesn't know it"},
}


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Close the leaks of a half-built app without breaking it."
    )
    commands = parser.add_subparsers(required=True)
    needs = ("--app", "--plan", "--folder", "--backup")
    add_command(commands, "record", run_record, needs)
    add_command(commands, "check", run_check, ("--app",))
    adding = add_command(
        commands,
        "add-checks",
        run_add_checks,
        ("--app", "--backup"),
        ("--main-branch",),
    )
    describe_checks(adding)
    add_command(commands, "plant", run_plant, ("--app",), ("--main-branch",))
    proving = add_command(commands, "prove-checks", run_prove_checks)
    proving.add_argument("repo", type=repo_name, help="owner/name")
    proving.add_argument("--title", default=NAME, help="what add-checks called them")
    for name in ("--planted", "--clean"):
        proving.add_argument(name, type=full_commit, required=True, help="a commit")
    agreeing = add_command(commands, "agree", run_agree, ("--folder", "--yes"))
    agreeing.add_argument(
        "--but",
        type=number,
        action="append",
        default=[],
        metavar="NUMBER",
        help="a number that the person left out",
    )
    needs = ("--app", "--folder", "--yes", "--backup")
    replacing = add_command(commands, "key", run_key, needs[:2], needs[2:])
    describe_key(replacing)
    beginning = add_command(commands, "begin", run_begin, needs, ("--main-branch",))
    finishing = add_command(commands, "finish", run_finish, needs[:3], ("--plan",))
    finishing.add_argument(
        "--undo", default="", help="how to undo what a revert doesn't bring back"
    )
    dropping = add_command(commands, "drop", run_drop, ("--folder",))
    for command in (replacing, beginning, finishing, dropping):
        command.add_argument("number", type=number, help="its number on the list")
    return parser


def add_command(
    commands: Any,
    name: str,
    run: Callable[[argparse.Namespace], str],
    needs: Iterable[str] = (),
    takes: Iterable[str] = (),
) -> argparse.ArgumentParser:
    """Add a command, with the options it needs and those it can take."""
    command: argparse.ArgumentParser = commands.add_parser(name, help=run.__doc__)
    for option in needs:
        command.add_argument(option, required=True, **OPTIONS[option])
    for option in takes:
        command.add_argument(option, **OPTIONS[option])
    command.set_defaults(run=run)
    return command


def describe_checks(command: argparse.ArgumentParser) -> None:
    """Add what differs from one app's checks to the next."""
    command.add_argument("--app-name", required=True, help="what the app is called")
    command.add_argument("--python", default="3.13", help="the version that it needs")
    for name, what in (
        ("--install", "what a fresh computer needs first, like npm ci"),
        ("--also", "a check that the app has already, like npm test"),
    ):
        command.add_argument(
            name, action="append", default=[], metavar="COMMAND", help=what
        )


def describe_key(command: argparse.ArgumentParser) -> None:
    """Add what's special about one key, and the step that's finished."""
    command.add_argument("--done", choices=STEPS, help="the step that's finished")
    command.add_argument(
        "--message", metavar="ID", help="their answer about turning the old key off"
    )
    command.add_argument(
        "--misused",
        action=argparse.BooleanOptionalAction,
        help="someone is misusing it right now",
    )
    command.add_argument(
        "--unused",
        action=argparse.BooleanOptionalAction,
        help="the person says nothing uses it any more",
    )
    command.add_argument(
        "--phones",
        action=argparse.BooleanOptionalAction,
        help="whether people have a phone app of it",
    )


def main(
    argv: list[str] | None = None, api: str = API, fetch: Fetch = fetch_json
) -> int:
    """Run one command, or say why it stopped."""
    given = argparse.Namespace(api=api, fetch=fetch)
    options = build_parser().parse_args(argv, given)
    try:
        print(options.run(options))
    except STOPS as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
