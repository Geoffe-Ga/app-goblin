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
