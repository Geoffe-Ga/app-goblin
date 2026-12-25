"""Check what the scheduled scans found, and file what's new and really there.

    known --scan SCAN FILE   say whether to scan now, and save what was filed before
    file --scan SCAN FILE    read Claude's answer, check it against the code, file it
    packages                 file GitHub's own warnings about packages

It runs in the app's own GitHub workflow, from the top of the app's repo. Exit
codes: 0 done, also when there was nothing to file. 1 it failed, and why. 2 wrong
command.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from goblin.github.client import Client, HelperError
from goblin.github.repo import look_at_repo
from goblin.scans.filing import Draft, Run, draft_findings, file_worst, filed_before
from goblin.scans.finding import BadAnswerError, read_answer
from goblin.scans.packages import draft_warning, read_warnings
from goblin.scans.private import NoPrivatePlaceError, known_alerts, tell_owner
from goblin.status.pause import read_pause

# GitHub sets all of these in a workflow, apart from the key.
NEEDED = (
    "GH_TOKEN",
    "GITHUB_API_URL",
    "GITHUB_OUTPUT",
    "GITHUB_REF",
    "GITHUB_REPOSITORY",
    "GITHUB_RUN_ID",
    "GITHUB_SERVER_URL",
    "GITHUB_SHA",
)
SCANS = ("security", "bugs")
PAUSED = "The app is paused, so nothing was scanned."
# Anyone can read these lines, so they say the same whether there's a hole or not.
IN_PRIVATE = (
    " This repo is public. What someone could misuse is never filed here. Only people "
    "who can change the repo find it, under Security, then Code scanning."
)
NO_PUBLIC_WARNINGS = (
    "In a public repo nothing about packages is filed. Only people who can change the "
    "repo see GitHub's own warnings, under Security."
)


def save_known(client: Client, run: Run, options: argparse.Namespace) -> str:
    """Save what earlier scans filed, for the scan to read.

    The workflow goes on only after ready=true.
    """
    if read_pause(client, run.repo):
        return PAUSED
    known = [
        {name: issue[name] for name in ("title", "state", "body")}
        for issue in filed_before(client, run.repo)
    ]
    filed = len(known)
    if is_public(client, run):
        known += _told(client, run, options.scan)
    options.path.write_text(json.dumps(known, indent=2) + "\n", encoding="utf-8")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write("ready=true\n")
    return f"Earlier scans filed {filed}."


def _told(client: Client, run: Run, scan: str) -> list[dict[str, str]]:
    """Return what the owner was told before.

    Without the private place, a security scan would find things that can't go
    anywhere. Plain bugs still can.
    """
    try:
        return known_alerts(client, run.repo)
    except NoPrivatePlaceError:
        if scan == "security":
            raise
        return []


def file_answer(client: Client, run: Run, options: argparse.Namespace) -> str:
    """File what's new in Claude's answer, and tell only the owner about a hole."""
    found = read_answer(options.path)
    drafts = draft_findings(run, found)
    if is_public(client, run):
        in_security = options.scan == "security"
        holes = {each.fingerprint for each in found if each.hole or in_security}
        return _file_in_public(client, run, drafts, holes)
    text = file_worst(client, run.repo, drafts).text
    if dropped := len(found) - len(drafts):
        text += f" {dropped} dropped, because the code doesn't show it."
    return text


def _file_in_public(
    client: Client, run: Run, drafts: list[Draft], holes: set[str]
) -> str:
    """File the plain bugs, and then tell the owner about the holes.

    What was dropped may have been a hole, so the public log leaves its count out.
    """
    plain = [draft for draft in drafts if draft.fingerprint not in holes]
    private = [draft for draft in drafts if draft.fingerprint in holes]
    text = file_worst(client, run.repo, plain).text + IN_PRIVATE
    try:
        tell_owner(client, run.repo, main_branch(client, run), private)
    except HelperError:
        print(text)
        raise
    return text


def file_packages(client: Client, run: Run, _: argparse.Namespace) -> str:
    """File GitHub's own warnings about the packages this app uses."""
    if read_pause(client, run.repo):
        return PAUSED
    if is_public(client, run):
        return NO_PUBLIC_WARNINGS
    warnings = read_warnings(client, run.repo)
    drafts = [draft_warning(run, warning) for warning in warnings]
    return file_worst(client, run.repo, drafts).text


def is_public(client: Client, run: Run) -> bool:
    """Say whether anyone can read what gets filed. Only a clear no counts."""
    return look_at_repo(client, run.repo)["private"] is not True


def main_branch(client: Client, run: Run) -> tuple[str, str]:
    """Return the commit and the branch, which has to be the main one.

    On another branch, a pull request could show an alert to everyone.
    """
    main = f"refs/heads/{look_at_repo(client, run.repo)['default_branch']}"
    if os.environ["GITHUB_REF"] != main:
        raise NoPrivatePlaceError
    return run.commit, main


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Check what the scheduled scans found, and file what's new."
    )
    commands = parser.add_subparsers(required=True)
    known = commands.add_parser("known", help="say whether to scan now")
    known.set_defaults(run=save_known)
    file = commands.add_parser("file", help="check Claude's answer and file it")
    file.set_defaults(run=file_answer)
    for command in (known, file):
        command.add_argument("--scan", choices=SCANS, required=True)
        command.add_argument("path", type=Path, metavar="FILE")
    packages = commands.add_parser("packages", help="file warnings about packages")
    packages.set_defaults(run=file_packages)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command, and say what came of it."""
    options = build_parser().parse_args(argv)
    given = {name: os.environ.get(name, "") for name in NEEDED}
    if missing := [name for name, value in given.items() if not value]:
        print(f"Not set: {', '.join(missing)}.", file=sys.stderr)
        return 1
    client = Client(given["GH_TOKEN"], given["GITHUB_API_URL"])
    run = Run(
        repo=given["GITHUB_REPOSITORY"],
        folder=Path.cwd(),
        commit=given["GITHUB_SHA"],
        server=given["GITHUB_SERVER_URL"],
        number=given["GITHUB_RUN_ID"],
    )
    try:
        print(options.run(client, run, options))
    except (BadAnswerError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
