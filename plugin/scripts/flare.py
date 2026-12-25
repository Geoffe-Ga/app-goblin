"""Turn one sentence into an issue that somebody can pick up.

    near OWNER/REPO --about WORDS [--file PATH]
                          list the issues that could be about the same thing
    file OWNER/REPO --folder CLONE --draft FILE
                          file the report, or add it to the first one about that code
    again OWNER/REPO NUMBER --folder CLONE --draft FILE
                          add it to an issue that says the same in other words
    ask OWNER/REPO NUMBER say what the person has to read, and the one question
    answer OWNER/REPO NUMBER now|backlog --version VERSION --message ID --from chat
                          keep their answer, and let it be built

It answers in JSON. Each line of code in a draft has to be in the clone as it is now.

Exit codes: 0 done, 1 GitHub failed or no key, 2 wrong command, 3 repo out of reach,
4 refused, and why.
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from goblin.approvals.report_yes import BACKLOG, NOW
from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.flare.answer import answer, read_asked
from goblin.flare.draft import read_report
from goblin.flare.filer import add_to_first, file_report
from goblin.flare.repeats import find_near
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_command, number
from goblin.github.issues import list_issues
from goblin.github.repo import find_cause

NOT_DONE = 4


def run_near(client: Client, options: argparse.Namespace) -> Any:
    """List what could be the same thing. An empty list is an answer too."""
    issues = list_issues(client, options.repo)
    return {"near": find_near(issues, options.about, options.files)}


def run_file(client: Client, options: argparse.Namespace) -> Any:
    """File a report."""
    report = read_report(options.draft, options.folder)
    return file_report(client, options.repo, options.folder, report)


def run_again(client: Client, options: argparse.Namespace) -> Any:
    """Add a report to the first one."""
    report = read_report(options.draft, options.folder)
    return add_to_first(client, options.repo, options.number, report)


def run_ask(client: Client, options: argparse.Namespace) -> Any:
    """Return the question about a report as it is now."""
    return read_asked(client, options.repo, options.number).as_dict()


def run_answer(client: Client, options: argparse.Namespace) -> Any:
    """Keep the person's answer."""
    yes = Yes(options.message, options.source)
    asked = read_asked(client, options.repo, options.number)
    choice = (options.choice, options.version)
    return answer(client, options.repo, asked, choice, yes)


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Turn one sentence into an issue that somebody can pick up."
    )
    commands = parser.add_subparsers(required=True)
    looking = add_command(
        commands, "near", run_near, "list the issues that could be the same thing"
    )
    looking.add_argument(
        "--about", required=True, help="what they said, and other words for it"
    )
    looking.add_argument(
        "--file",
        dest="files",
        action="append",
        default=[],
        help="a file with the code in it, named from the top of the repo",
    )
    filing = add_command(commands, "file", run_file, "file the report, once")
    adding = add_command(commands, "again", run_again, "add it to the first report")
    asking = add_command(commands, "ask", run_ask, "say what to ask about a report")
    answering = add_command(commands, "answer", run_answer, "keep the person's answer")
    for command in (adding, asking, answering):
        command.add_argument("number", type=number, help="the first report's number")
    answering.add_argument("choice", choices=(NOW, BACKLOG))
    answering.add_argument(
        "--version", required=True, help="as it was when the person saw the question"
    )
    answering.add_argument("--message", required=True, help="its id, or its time")
    answering.add_argument(
        "--from",
        dest="source",
        type=Source,
        required=True,
        help="where you read it. Only the person's own message in chat counts.",
    )
    for command in (filing, adding):
        command.add_argument(
            "--folder", type=Path, required=True, help="a clone of the app's repo"
        )
        command.add_argument(
            "--draft", type=Path, required=True, help="the report, as JSON"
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
    except ApprovalError as error:
        print(error, file=sys.stderr)
        return NOT_DONE
    return 0


if __name__ == "__main__":
    sys.exit(main())
