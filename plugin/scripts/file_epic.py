"""Turn the scoped plan into epics and issues.

    write --folder APP   check epic.json, and make a page for each epic and issue
    show --folder APP    print the list that needs a yes, just before you show it
    file OWNER/REPO --folder APP --message ID
                         file it on GitHub, once, after the yes

APP is a clone of the app's repo, because issues name files that are really there.
The data is docs/goblin/epic.json. The pages go to docs/goblin/epic, the list for the
person to EPIC.md, and the risky changes on it to RISKS.md.

Exit codes: 0 done, 1 stopped, and why, 2 wrong command, 3 repo out of reach.
"""

import argparse
import os
import sys
from itertools import chain
from pathlib import Path

from goblin.approvals.source import ApprovalError
from goblin.design.parts import read_look
from goblin.design.picks import PicksError
from goblin.epic.checks import check_files, check_look, check_order, check_scope
from goblin.epic.data import Epic, count, read_epics, refuse
from goblin.epic.filer import Filed, Filer, StoppedError, check_yes, report
from goblin.epic.page import make_pages, pages_folder, save_pages
from goblin.epic.preview import make_list, show
from goblin.github.client import API, Client, HelperError
from goblin.github.commands import add_command
from goblin.github.repo import find_cause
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
    commands = parser.add_subparsers(required=True)
    writing = commands.add_parser(
        "write", help="check epic.json, and make a page for each epic and issue"
    )
    writing.set_defaults(run=run_write)
    showing = commands.add_parser("show", help="print the list that needs a yes")
    showing.set_defaults(run=run_show)
    about = "file it on GitHub, once, after the yes"
    filing = add_command(commands, "file", run_file, about)
    filing.add_argument(
        "--message",
        required=True,
        help="the person's yes to the epic, which you read in chat yourself",
    )
    for command in (writing, showing, filing):
        command.add_argument(
            "--folder", type=Path, required=True, help="a clone of the app's repo"
        )
    return parser


def run_write(_: Client, options: argparse.Namespace) -> str:
    """Write the pages, and return what to tell the person."""
    app = options.folder
    epics, scope = read_plan(app)
    save_pages(app, _make_all(app, epics, scope))
    issues = sum(len(epic.issues) for epic in epics)
    written = f"{count(issues, 'issue')} in {count(len(epics), 'epic')}"
    return (
        f"Wrote {written}, in {pages_folder(app)}. The scope guessed {scope.issues}. "
        f"The first one is {epics[0].issues[0].id}."
    )


def run_show(_: Client, options: argparse.Namespace) -> str:
    """Return the list for the person, once its fingerprint was taken."""
    return show(options.folder, _make_all(options.folder, *read_plan(options.folder)))


def run_file(client: Client, options: argparse.Namespace) -> str:
    """File what's missing, and return what became of all of it."""
    return file_plan(client, options, *read_plan(options.folder))


def file_plan(
    client: Client, options: argparse.Namespace, epics: tuple[Epic, ...], scope: Scope
) -> str:
    """File a plan that was checked, after the yes to it.

    Raises:
        ApprovalError: The yes doesn't cover the plan as it is.
        HelperError: GitHub failed, or doesn't hold the plan.
    """
    check_yes(client, options.repo, options.folder, options.message)
    filer = Filer(client, options.repo, options.folder, scope)
    done: list[Filed] = []
    try:
        for each in filer.file(epics):
            done.append(each)
    except HelperError as error:
        cause = find_cause(client, options.repo, error)
        raise StoppedError(cause, done) from error
    return report([*done, *filer.left_over(epics)])


def _make_all(app: Path, epics: tuple[Epic, ...], scope: Scope) -> dict[Path, str]:
    """Return every page there is about the epics, by its place in the app."""
    return make_pages(app, epics, scope) | make_list(app, epics, scope.spec.title)


def read_plan(app: Path) -> tuple[tuple[Epic, ...], Scope]:
    """Return the epics and the scope they carry out, once both were checked.

    Raises:
        SpecError: Something is wrong with them. It lists every problem.
        PicksError: The design is behind a link that leads out of the app.
        OSError: A file can't be read.
    """
    if not (app / ".git").exists():
        raise SpecError(NO_REPO.format(app))
    scope = read_scope(app, read_spec(app))
    epics = read_epics(app)
    problems = chain(
        check_scope(epics, scope),
        check_look(epics, read_look(app)),
        check_order(epics),
        check_files(epics, app),
    )
    refuse(app, list(problems))
    return epics, scope


def main(arguments: list[str] | None = None, api: str = API) -> int:
    """Run one command, or say why it stopped."""
    options = build_parser().parse_args(arguments)
    key = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if "repo" in options and not key:
        print("No GitHub key. Set GH_TOKEN first.", file=sys.stderr)
        return 1
    client = Client(key or "", api)
    try:
        print(options.run(client, options))
    except HelperError as error:
        cause = find_cause(client, options.repo, error)
        print(cause, file=sys.stderr)
        return cause.exit_code
    except (SpecError, PicksError, ApprovalError, OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
