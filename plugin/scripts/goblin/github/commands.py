"""The parts every command of the GitHub helper shares."""

import argparse
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from goblin.github.client import Client
from goblin.github.repo import repo_name

FULL_COMMIT = re.compile(r"[0-9a-f]{40}")
WRONG_COMMIT = "write the full commit, 40 letters and digits"
WRONG_NUMBER = "write a number from 1 up"
NOTHING_NAMED = "name what to change"
UNREADABLE = "can't read text from {}"

# Does one job, and returns what to print as JSON.
Run = Callable[[Client, argparse.Namespace], Any]


def number(text: str) -> int:
    """Accept a whole number, like that of an issue or a pull request."""
    if not re.fullmatch(r"[1-9][0-9]*", text):
        raise argparse.ArgumentTypeError(WRONG_NUMBER)
    return int(text)


def full_commit(text: str) -> str:
    """Accept one exact commit, because a branch or a short name can move."""
    if not FULL_COMMIT.fullmatch(text):
        raise argparse.ArgumentTypeError(WRONG_COMMIT)
    return text


def text_from(path: str) -> str:
    """Read a long text from a file, or from standard input for a dash."""
    try:
        return _read_bytes(path).decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise argparse.ArgumentTypeError(UNREADABLE.format(path)) from error


def _read_bytes(path: str) -> bytes:
    """Read a file, or standard input for a dash."""
    return sys.stdin.buffer.read() if path == "-" else Path(path).read_bytes()


def add_body(parser: argparse.ArgumentParser, *, required: bool) -> None:
    """Let a command take a long text, which a command line would garble."""
    parser.add_argument(
        "--body-file",
        dest="body",
        type=text_from,
        required=required,
        metavar="FILE",
        help="a file that holds the text, or - for standard input",
    )


def named_changes(options: argparse.Namespace, **more: Any) -> dict[str, Any]:
    """Return what an edit names, and stop before an edit that names nothing.

    An empty edit works on GitHub, so a forgotten option would look like success.
    """
    named = {"title": options.title, "body": options.body} | more
    changes = {name: value for name, value in named.items() if value is not None}
    if not changes:
        options.refuse(NOTHING_NAMED)
    return changes


def add_edit(commands: Any, run: Run, about: str) -> argparse.ArgumentParser:
    """Add a command that changes the title or text of something numbered."""
    edit = add_command(commands, "edit", run, about)
    edit.add_argument("number", type=number)
    edit.add_argument("--title")
    add_body(edit, required=False)
    edit.set_defaults(refuse=edit.error)
    return edit


def add_command(
    commands: Any, name: str, run: Run, about: str
) -> argparse.ArgumentParser:
    """Add a command that works on one repo."""
    parser: argparse.ArgumentParser = commands.add_parser(
        name, help=about, description=about
    )
    parser.add_argument("repo", type=repo_name, help="owner/name")
    parser.set_defaults(run=run)
    return parser
