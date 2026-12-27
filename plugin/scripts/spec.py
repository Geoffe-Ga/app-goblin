"""Turn an app's spec from data into a page.

    write --folder APP               make SPEC.md from spec.json, in docs/goblin
    trace --folder APP               find answers and decisions with no feature
    slider --folder APP --out FILE   make the scope slider's input from the same data
    ready --folder APP --message ID  say whether anything may be built from it yet

APP is the app's repo, or the folder where its planning files wait. The page is
always made from the data. One that someone changed by hand isn't replaced.

Exit codes: 0 done, 1 stopped, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.decide.sheet import DecisionsError
from goblin.spec.data import SpecError, read_spec, spec_path
from goblin.spec.page import save_page
from goblin.spec.slider_export import save_slider_input
from goblin.spec.status import check_ready
from goblin.spec.trace import trace
from goblin.state.look import WAITS

NOT_AGREED = (
    "The answers in IDEA.md still wait for a yes, so nothing was written. Play them "
    "back with the interview skill, and store the yes with interview.py. A yes to the "
    "decisions doesn't cover them."
)


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Turn an app's spec from data into a page."
    )
    commands = parser.add_subparsers(required=True)
    writing = commands.add_parser("write", help="make SPEC.md from spec.json")
    writing.set_defaults(run=run_write)
    tracing = commands.add_parser(
        "trace", help="list the answers and decisions that no feature carries out"
    )
    tracing.set_defaults(run=run_trace)
    sizing = commands.add_parser("slider", help="make the scope slider's input")
    sizing.add_argument(
        "--out", type=Path, required=True, help="a new file outside the app's folder"
    )
    sizing.add_argument(
        "--code", type=Path, help="a half-built app's code, if it isn't in the folder"
    )
    sizing.set_defaults(run=run_slider)
    going = commands.add_parser("ready", help="say whether building may start")
    going.add_argument("--message", help="their yes to the scope, by its id or time")
    going.set_defaults(run=run_ready)
    for command in (writing, tracing, sizing, going):
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's repo or folder"
        )
    return parser


def run_write(options: argparse.Namespace) -> str:
    """Make the page, and return what to tell the person.

    Raises:
        SpecError: The interview's answers wait for a yes, so they may still change.
    """
    spec = read_spec(options.folder)
    idea = spec_path(options.folder).with_name("IDEA.md")
    if idea.is_file() and WAITS.search(
        idea.read_text(encoding="utf-8", errors="replace")
    ):
        raise SpecError(NOT_AGREED)
    page = save_page(options.folder, spec)
    said = (
        f"Wrote {page}. Features: {len(spec.features)}. "
        f"Issues at the widest: about {spec.widest}."
    )
    if page.with_name("SCOPE.md").exists():
        said += " It holds every size again, so make the slider and ask for the scope."
    return said


def run_trace(options: argparse.Namespace) -> str:
    """Return the proof that nothing they settled was left out."""
    return trace(options.folder, read_spec(options.folder))


def run_slider(options: argparse.Namespace) -> str:
    """Make the scope slider's input, and return what to do with it."""
    spec = read_spec(options.folder)
    trace(options.folder, spec)
    save_slider_input(options.folder, spec, options.out, options.code or options.folder)
    return f"Wrote {options.out}. Give it to the scope slider's build.py."


def run_ready(options: argparse.Namespace) -> str:
    """Return the go-ahead for the steps after the scope."""
    return check_ready(options.folder, options.message)


def main(arguments: list[str] | None = None) -> int:
    """Run one command, or say why nothing was written."""
    options = build_parser().parse_args(arguments)
    try:
        print(options.run(options))
    except (SpecError, DecisionsError, OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
