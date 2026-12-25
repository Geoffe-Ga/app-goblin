"""Take an app from its repo to an address that people can open.

    prepare FOLDER   add the files that a web app needs to run on Railway
    live FOLDER      check the first live version, and remember its address
    secrets FOLDER   name the keys that are missing on Railway, or left in the code
    budget FOLDER    keep what the person set as an alert for Railway's bill
    backup FOLDER    keep the proof of a tested backup, from the log of a deploy
    watch FOLDER     follow a deploy, and say when to go back to the last good one

Exit codes: 0 done, 1 it wasn't done, and why, 2 wrong command.
"""

import argparse
import re
import sys
from pathlib import Path

from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.deploy.backup import BackupError, read_proof
from goblin.deploy.budget import Budget, BudgetError, read, save
from goblin.deploy.first_look import find_problems
from goblin.deploy.prepare import CannotPrepareError, Settings, prepare
from goblin.deploy.record import RecordError, change_live, read_live
from goblin.deploy.secrets import NAME, Needed, find_in_code, find_needed
from goblin.deploy.site import BadAddressError, clean_address, open_site
from goblin.deploy.watch import Clock, Outcome, explain, follow
from goblin.github.repo import repo_name
from goblin.safety.secrets import GitError

COMMIT = re.compile(r"[0-9a-f]{40}")
WRONG_COMMIT = "write the whole commit, all 40 letters and digits"
IN_CODE = (
    "Stop. There's a key or a password in the code, so don't put it online yet. "
    "Replace it where it came from, turn the old one off, and take it out of the "
    "code. The new one goes into Railway's settings only."
)
MISSING = (
    "Railway doesn't have these yet. The person types each one there, and never in "
    "chat: open the service, then Variables, then New Variable."
)
NO_ANSWER = "Name their answer with --message, and where you read it with --from."
HALF_AN_ANSWER = "Say what they chose about the email too, with --alert or --no-alert."
NOT_LIVE = 'There\'s no address in live.json. Run "deploy.py live" first.'


class NotReadyError(Exception):
    """The live app isn't what it should be. The message says how."""


STOPS = (
    ApprovalError,
    BackupError,
    BadAddressError,
    BudgetError,
    GitError,
    NotReadyError,
    RecordError,
)


def stop_at_secrets(app: Path, settled: list[str]) -> None:
    """Refuse to go on while a key or a password is in the code."""
    if found := find_in_code(app, settled):
        raise NotReadyError("\n".join([IN_CODE, *(f"- {each}" for each in found)]))


def run_secrets(options: argparse.Namespace) -> list[str]:
    """Look for keys in the code, then name the ones that Railway lacks."""
    stop_at_secrets(options.folder, options.settled)
    needed = find_needed(options.folder)
    missing = [each for each in needed if each.name not in options.on_railway]
    if missing:
        raise NotReadyError("\n".join([MISSING, *map(_describe, missing)]))
    if not needed:
        return ["The app needs no keys or settings."]
    return ["Railway has everything the app needs:", *map(_describe, needed)]


def _describe(needed: Needed) -> str:
    """Write one setting as a line of a list."""
    return f"- {needed.name}: {needed.reason}"


def run_prepare(options: argparse.Namespace) -> list[str]:
    """Write the files that Railway needs, and say what comes next."""
    stop_at_secrets(options.folder, options.settled)
    settings = Settings(
        app_name=options.app_name,
        repo=options.repo,
        server=options.server,
        branch=options.branch,
        change=options.change_database,
    )
    written = prepare(options.folder, settings, replace=options.replace)
    if not written:
        return ["The app already has every file that Railway needs."]
    return [
        *(f"Wrote {name}" for name in written),
        "Run the app's own checks, then send these files in a pull request.",
    ]


def run_live(options: argparse.Namespace) -> list[str]:
    """Check the first live version, and remember where it is."""
    address = clean_address(options.address)
    if problems := [*find_problems(open_site(address))]:
        raise NotReadyError("\n".join(["Don't share the link yet.", *problems]))
    change_live(options.folder, address=address)
    return [
        f"{address} is live as a test version, and sign-ups are closed.",
        # Without an answer this stops here, because setup isn't finished.
        *read(options.folder).describe(),
        "Send docs/goblin/live.json in a pull request.",
    ]


def run_budget(options: argparse.Namespace) -> list[str]:
    """Keep the person's answer about the bill, or say what it was."""
    if options.alert is not None or options.no_alert:
        if not (options.message and options.source):
            raise NotReadyError(NO_ANSWER)
        answer = Yes(options.message, options.source)
        save(options.folder, Budget(options.alert, options.hard_limit), answer)
    elif options.hard_limit is not None:
        raise NotReadyError(HALF_AN_ANSWER)
    return [*read(options.folder).describe()]


def run_backup(options: argparse.Namespace) -> list[str]:
    """Keep what a deploy's log says about the backup that it tested."""
    log = options.log.read_text(encoding="utf-8", errors="replace")
    proof = read_proof(log)
    change_live(options.folder, backup=proof)
    return [
        f"The backup from {proof['at']} restored whole: {proof['tables']} tables and "
        f"{proof['rows']} rows."
    ]


def run_watch(options: argparse.Namespace) -> list[str]:
    """Follow the deploy of one commit until it's settled."""
    address = read_live(options.folder).get("address")
    if not address:
        raise NotReadyError(NOT_LIVE)
    ask = open_site(clean_address(str(address)))
    report = follow(ask, options.commit, options.minutes, Clock())
    said = explain(report, options.commit, options.before)
    if report.outcome is not Outcome.LIVE:
        raise NotReadyError(said)
    return [said]


def commit_name(text: str) -> str:
    """Accept a whole commit, because a short one can fit two."""
    if not COMMIT.fullmatch(text):
        raise argparse.ArgumentTypeError(WRONG_COMMIT)
    return text


def setting_name(text: str) -> str:
    """Accept a name and nothing else, so a value can't be passed by mistake."""
    if not NAME.fullmatch(text):
        raise argparse.ArgumentTypeError("give only the name, and never the value")
    return text


def add_settled(command: argparse.ArgumentParser) -> None:
    """Let the person say that something isn't a secret."""
    command.add_argument(
        "--settled",
        action="append",
        default=[],
        metavar="PLACE",
        help="a place that the person looked at and that holds no secret, as this "
        "script names it, like salon/server.py:12",
    )


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Take an app from its repo to an address that people can open."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    preparing = commands.add_parser(
        "prepare", help="add the files that a web app needs to run on Railway"
    )
    preparing.add_argument("folder", type=Path, help="a clone of the app's repo")
    preparing.add_argument("--app-name", required=True, help="its name on Railway")
    preparing.add_argument("--repo", type=repo_name, required=True, help="owner/name")
    preparing.add_argument(
        "--server", required=True, help="where the server is, like salon.server:app"
    )
    preparing.add_argument("--branch", default="main", help="the repo's main branch")
    preparing.add_argument(
        "--change-database",
        default="",
        metavar="COMMAND",
        help='for an app with Postgres: what changes it, like "alembic upgrade head"',
    )
    preparing.add_argument(
        "--replace", action="store_true", help="replace files that differ"
    )
    add_settled(preparing)
    preparing.set_defaults(run=run_prepare)
    looking = commands.add_parser(
        "live", help="check the first live version, and remember its address"
    )
    looking.add_argument("folder", type=Path, help="a clone of the app's repo")
    looking.add_argument("--address", required=True, help="the one Railway gave it")
    looking.set_defaults(run=run_live)
    keeping = commands.add_parser(
        "secrets", help="name the keys that Railway lacks, or that are in the code"
    )
    keeping.add_argument("folder", type=Path, help="a clone of the app's repo")
    keeping.add_argument(
        "--on-railway",
        type=setting_name,
        nargs="*",
        default=[],
        metavar="NAME",
        help="the names that Railway has, without their values",
    )
    add_settled(keeping)
    keeping.set_defaults(run=run_secrets)
    paying = commands.add_parser(
        "budget",
        help="keep what the person set as an alert for the bill, or say what it was",
    )
    paying.add_argument("folder", type=Path, help="a clone of the app's repo")
    alert = paying.add_mutually_exclusive_group()
    alert.add_argument("--alert", type=int, help="the dollars that bring an email")
    alert.add_argument(
        "--no-alert", action="store_true", help="the person said that they want none"
    )
    paying.add_argument(
        "--hard-limit", type=int, help="the dollars that take everything offline"
    )
    paying.add_argument("--message", help="the id or time of the person's answer")
    paying.add_argument(
        "--from",
        dest="source",
        type=Source,
        help="where you read the answer: chat, issue, comment, file, page or agent. "
        "Only the person's own message in chat counts.",
    )
    paying.set_defaults(run=run_budget)
    proving = commands.add_parser(
        "backup", help="keep the proof of a tested backup, from the log of a deploy"
    )
    proving.add_argument("folder", type=Path, help="a clone of the app's repo")
    proving.add_argument(
        "--log", type=Path, required=True, help="a file with the deploy's log"
    )
    proving.set_defaults(run=run_backup)
    watching = commands.add_parser(
        "watch", help="follow a deploy, and say when to go back to the last good one"
    )
    watching.add_argument("folder", type=Path, help="a clone of the app's repo")
    watching.add_argument(
        "--commit", type=commit_name, required=True, help="the one that was merged"
    )
    watching.add_argument(
        "--before", type=commit_name, required=True, help="the last good one"
    )
    watching.add_argument(
        "--minutes", type=int, default=8, help="how long to look, 8 if left out"
    )
    watching.set_defaults(run=run_watch)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why it couldn't be done."""
    options = build_parser().parse_args(argv)
    try:
        lines = options.run(options)
    except CannotPrepareError as error:
        print(f"Nothing was written. {error}", file=sys.stderr)
        return 1
    except STOPS as error:
        print(error, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"This stopped before it was done: {error}", file=sys.stderr)
        return 1
    print(*lines, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
