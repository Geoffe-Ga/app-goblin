"""Check what comes in from outside, and what's about to go out."""

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from goblin.github.client import API, Client, HelperError
from goblin.github.repo import repo_name
from goblin.safety.packages import Wanted, check
from goblin.safety.pins import find_unpinned
from goblin.safety.quote import quote, show_hidden
from goblin.safety.registries import REGISTRIES, NoAnswerError, fetch_json
from goblin.safety.secrets import GitError, scan
from goblin.safety.trusted_read import NotOnMainError, read_from_main
from goblin.safety.workflow_reader import UnreadableError
from goblin.safety.workflows import check_workflows

PASSED, STOPPED, NOT_CHECKED = 0, 1, 3


def run_quote(arguments: argparse.Namespace) -> int:
    """Quote standard input, whatever it holds."""
    text = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    print(quote(text, arguments.source).text)
    return PASSED


def run_package(arguments: argparse.Namespace) -> int:
    """Check one package, and stop when it can't be checked."""
    wanted = Wanted(
        registry=arguments.registry,
        name=arguments.name,
        version=arguments.version,
        replaces=arguments.replaces,
        name_confirmed=arguments.name_confirmed,
    )
    try:
        report = check(wanted, fetch_json, datetime.now(UTC))
    except NoAnswerError as error:
        label = REGISTRIES[wanted.registry].label
        print(
            f"Not checked, so don't add it yet. {label} couldn't be read: {error}.",
            file=sys.stderr,
        )
        return NOT_CHECKED
    print(report.text)
    return PASSED if report.passed else STOPPED


def run_secrets(arguments: argparse.Namespace) -> int:
    """Look for secrets in what's about to be pushed."""
    try:
        report = scan(arguments.repo, arguments.remote, frozenset(arguments.settled))
    except GitError as error:
        print(f"Not checked, so don't push yet. {error}.", file=sys.stderr)
        return NOT_CHECKED
    print(report.text)
    return PASSED if report.passed else STOPPED


def run_workflows(arguments: argparse.Namespace) -> int:
    """Check that no workflow hands the owner's keys to strangers."""
    report = check_workflows(arguments.repo)
    print(report.text)
    if report.problems:
        return STOPPED
    return NOT_CHECKED if report.unread else PASSED


def run_pins(arguments: argparse.Namespace) -> int:
    """Check that each outside action in some workflows is pinned."""
    code = PASSED
    for path in arguments.files:
        name = show_hidden(str(path))
        try:
            unpinned = list(find_unpinned(path.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError, UnreadableError):
            print(f"{name} couldn't be read, so it isn't checked.", file=sys.stderr)
            code = NOT_CHECKED if code == PASSED else code
            continue
        for action in unpinned:
            print(f"{name}, line {action.line}: {action.reason}.")
            code = STOPPED
    if code == PASSED:
        print("Each outside action is pinned to a full commit.")
    return code


def run_rules(arguments: argparse.Namespace) -> int:
    """Print a file as it stands on the main branch."""
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return NOT_CHECKED
    try:
        print(read_from_main(Client(key, API), arguments.repo, arguments.path))
    except HelperError as error:
        print(error, file=sys.stderr)
        return STOPPED if isinstance(error, NotOnMainError) else NOT_CHECKED
    return PASSED


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(prog="safety.py", description=__doc__)
    commands = parser.add_subparsers(required=True)

    quoting = commands.add_parser(
        "quote", help="mark words from outside as information, read from standard input"
    )
    quoting.add_argument(
        "--from",
        dest="source",
        required=True,
        metavar="SOURCE",
        help='where the words came from, like "issue 12"',
    )
    quoting.set_defaults(run=run_quote)

    package = commands.add_parser(
        "package",
        help="check a package before adding it",
        epilog="Exit codes: 0 add it, 1 don't, 3 it couldn't be checked.",
    )
    package.add_argument("registry", choices=sorted(REGISTRIES))
    package.add_argument("name")
    package.add_argument("version", help="one exact version, like 2.1.0")
    package.add_argument(
        "--replaces",
        metavar="VERSION",
        help="the version in use, when the new one fixes a security warning in it",
    )
    package.add_argument(
        "--name-confirmed",
        action="store_true",
        help="the person said in chat that this exact name is the one they mean",
    )
    package.set_defaults(run=run_package)

    secrets = commands.add_parser(
        "secrets",
        help="find keys and passwords in what's about to be pushed",
        epilog="It checks the branch you're on, up to its newest commit. "
        "Before you push another branch, switch to it and run this again. "
        "If it lists commits that are pushed already, run git fetch first. "
        "Exit codes: 0 push it, 1 don't, 3 it couldn't be checked.",
    )
    secrets.add_argument(
        "--repo", type=Path, default=Path(), help="this folder if left out"
    )
    secrets.add_argument("--remote", default="origin", help="where the push goes")
    secrets.add_argument(
        "--settled",
        action="append",
        default=[],
        metavar="PLACE",
        help="a place that the person says is no secret, or is replaced: commit, "
        "file and line, like 1a2b3c4:app.py:3, or 1a2b3c4^:app.py:3 for a removed one. "
        "Add #2 for number 2 on that line. Put it in single quotes",
    )
    secrets.set_defaults(run=run_secrets)

    workflows = commands.add_parser(
        "workflows",
        help="check that a stranger's pull request never runs with the owner's keys",
        epilog="Exit codes: 0 fine, 1 a problem, 3 a file couldn't be checked.",
    )
    workflows.add_argument(
        "--repo", type=Path, default=Path(), help="the repo's folder"
    )
    workflows.set_defaults(run=run_workflows)

    pins = commands.add_parser(
        "pins",
        help="check that workflows pin each outside action to a full commit",
        epilog="Write it like actions/checkout@<40 letters and digits> # v7.0.1. "
        "Exit codes: 0 pinned, 1 not, 3 a file couldn't be checked.",
    )
    pins.add_argument("files", nargs="+", type=Path, help="the workflow files")
    pins.set_defaults(run=run_pins)

    rules = commands.add_parser(
        "rules",
        help="print a file of rules, approvals or settings from the main branch",
        epilog="Exit codes: 0 printed, 1 the main branch has no such file, "
        "3 it couldn't be read.",
    )
    rules.add_argument("repo", type=repo_name, help="owner/name")
    rules.add_argument("path", help="the file, like docs/goblin/SPEC.md")
    rules.set_defaults(run=run_rules)
    return parser


def main(arguments: list[str] | None = None) -> int:
    """Run one command and return its exit code."""
    parsed = build_parser().parse_args(arguments)
    code: int = parsed.run(parsed)
    return code


if __name__ == "__main__":
    sys.exit(main())
