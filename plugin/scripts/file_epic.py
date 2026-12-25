"""Turn the scoped plan into epics and issues.

    write --folder APP   check epic.json, and make a page for each epic and issue

APP is a clone of the app's repo, because issues name files that are really there.
The data is docs/goblin/epic.json, and the pages go to docs/goblin/epic.

Exit codes: 0 done, 1 nothing was written, and why, 2 wrong command.
"""

import argparse
import sys
from itertools import chain
from pathlib import Path

from goblin.epic.checks import check_files, check_order, check_scope
from goblin.epic.data import Epic, read_epics, refuse
from goblin.epic.page import save_pages
from goblin.scope.choices import Scope, read_scope
from goblin.spec.data import SpecError, read_spec

NO_REPO = (
    "{} isn't a clone of a repo. Set up the repo first, so that issues can name files "
    "and scripts that are really there."
)


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Turn the scoped plan into epics and issues."
    )
    writing = parser.add_subparsers(required=True).add_parser(
        "write", help="check epic.json, and make a page for each epic and issue"
    )
    writing.add_argument(
        "--folder", type=Path, required=True, help="a clone of the app's repo"
    )
    writing.set_defaults(run=run_write)
    return parser


def run_write(options: argparse.Namespace) -> str:
    """Write the pages, and return what to tell the person."""
    app = options.folder
    epics, scope = read_plan(app)
    folder = save_pages(app, epics, scope)
    issues = sum(len(epic.issues) for epic in epics)
    written = "1 issue" if issues == 1 else f"{issues} issues"
    return (
        f"Wrote {written} in {len(epics)} epics, in {folder}. The scope guessed "
        f"{scope.issues}. The first one is {epics[0].issues[0].id}."
    )


def read_plan(app: Path) -> tuple[tuple[Epic, ...], Scope]:
    """Return the epics and the scope they carry out, once both were checked.

    Raises:
        SpecError: Something is wrong with them. It lists every problem.
        OSError: A file can't be read.
    """
    if not (app / ".git").exists():
        raise SpecError(NO_REPO.format(app))
    scope = read_scope(app, read_spec(app))
    epics = read_epics(app)
    problems = chain(
        check_scope(epics, scope), check_order(epics), check_files(epics, app)
    )
    refuse(app, list(problems))
    return epics, scope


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
