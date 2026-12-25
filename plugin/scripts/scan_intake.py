"""Check what a scheduled scan found, and file what's new and really there.

    known FILE   say whether to scan now, and save what earlier scans filed
    file FILE    read Claude's answer, check it against the code and file it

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
from goblin.scans.filing import Run, file_new, filed_before
from goblin.scans.finding import BadAnswerError, read_answer
from goblin.status.pause import read_pause

# GitHub sets all of these in a workflow, apart from the key.
NEEDED = (
    "GH_TOKEN",
    "GITHUB_API_URL",
    "GITHUB_OUTPUT",
    "GITHUB_REPOSITORY",
    "GITHUB_RUN_ID",
    "GITHUB_SERVER_URL",
    "GITHUB_SHA",
)


PAUSED = "The app is paused, so nothing was scanned."


def save_known(client: Client, run: Run, path: Path) -> str:
    """Save what earlier scans filed, for the scan to read.

    A paused app gets no scan. The workflow goes on only after ready=true.
    """
    if read_pause(client, run.repo):
        return PAUSED
    known = [
        {name: issue[name] for name in ("title", "state", "body")}
        for issue in filed_before(client, run.repo)
    ]
    path.write_text(json.dumps(known, indent=2) + "\n", encoding="utf-8")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write("ready=true\n")
    return f"Earlier scans filed {len(known)}."


def file_answer(client: Client, run: Run, path: Path) -> str:
    """File what's new in Claude's answer."""
    return file_new(client, run, read_answer(path)).text


COMMANDS = {"known": save_known, "file": file_answer}


def main(argv: list[str] | None = None) -> int:
    """Run one command, and say what came of it."""
    parser = argparse.ArgumentParser(
        description="Check what a scheduled scan found, and file what's new."
    )
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("path", type=Path, metavar="FILE")
    options = parser.parse_args(argv)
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
        print(COMMANDS[options.command](client, run, options.path))
    except (BadAnswerError, HelperError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
