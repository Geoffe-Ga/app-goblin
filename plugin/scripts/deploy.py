"""Take an app from its repo to an address that people can open.

    prepare FOLDER   add the files that a web app needs to run on Railway
    live FOLDER      check the first live version, and remember its address
    watch FOLDER     follow a deploy, and say when to go back to the last good one

Exit codes: 0 done, 1 it wasn't done, and why, 2 wrong command.
"""

import argparse
import re
import sys
from pathlib import Path

from goblin.deploy.first_look import find_problems
from goblin.deploy.prepare import CannotPrepareError, Settings, prepare
from goblin.deploy.record import RecordError, change_live, read_live
from goblin.deploy.site import BadAddressError, clean_address, open_site
from goblin.deploy.watch import Clock, Outcome, explain, follow
from goblin.github.repo import repo_name

COMMIT = re.compile(r"[0-9a-f]{40}")
WRONG_COMMIT = "write the whole commit, all 40 letters and digits"
NOT_LIVE = 'There\'s no address in live.json. Run "deploy.py live" first.'


class NotReadyError(Exception):
    """The live app isn't what it should be. The message says how."""


def run_prepare(options: argparse.Namespace) -> list[str]:
    """Write the files that Railway needs, and say what comes next."""
    settings = Settings(
        app_name=options.app_name,
        repo=options.repo,
        server=options.server,
        branch=options.branch,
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
        "Send docs/goblin/live.json in a pull request.",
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
        "--replace", action="store_true", help="replace files that differ"
    )
    preparing.set_defaults(run=run_prepare)
    looking = commands.add_parser(
        "live", help="check the first live version, and remember its address"
    )
    looking.add_argument("folder", type=Path, help="a clone of the app's repo")
    looking.add_argument("--address", required=True, help="the one Railway gave it")
    looking.set_defaults(run=run_live)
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
    except (BadAddressError, NotReadyError, RecordError) as error:
        print(error, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"This stopped before it was done: {error}", file=sys.stderr)
        return 1
    print(*lines, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
