"""Turn an app's spec from data into a page.

    write --folder APP               make SPEC.md from spec.json, in docs/goblin
    slider --folder APP --out FILE   make the scope slider's input from the same data

APP is the app's repo, or the folder where its planning files wait. The page is
always made from the data. One that someone changed by hand isn't replaced.

Exit codes: 0 written, 1 nothing was written, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.spec.data import SpecError, read_spec
from goblin.spec.page import save_page
from goblin.spec.slider_export import save_slider_input


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Turn an app's spec from data into a page."
    )
    commands = parser.add_subparsers(required=True)
    writing = commands.add_parser("write", help="make SPEC.md from spec.json")
    writing.set_defaults(run=run_write)
    sizing = commands.add_parser("slider", help="make the scope slider's input")
    sizing.add_argument(
        "--out", type=Path, required=True, help="a new file outside the app's folder"
    )
    sizing.set_defaults(run=run_slider)
    for command in (writing, sizing):
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's repo or folder"
        )
    return parser


def run_write(options: argparse.Namespace) -> str:
    """Make the page, and return what to tell the person."""
    spec = read_spec(options.folder)
    page = save_page(options.folder, spec)
    said = (
        f"Wrote {page}. Features: {len(spec.features)}. "
        f"Issues at the widest: about {spec.widest}."
    )
    if page.with_name("SCOPE.md").exists():
        said += " It holds every size again, so make the slider and ask for the scope."
    return said


def run_slider(options: argparse.Namespace) -> str:
    """Make the scope slider's input, and return what to do with it."""
    save_slider_input(options.folder, read_spec(options.folder), options.out)
    return f"Wrote {options.out}. Give it to the scope slider's build.py."


def main(arguments: list[str] | None = None) -> int:
    """Run one command, or say why nothing was written."""
    options = build_parser().parse_args(arguments)
    try:
        print(options.run(options))
    except (SpecError, OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
