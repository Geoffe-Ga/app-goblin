"""List what's exposed in a half-built app, for one yes. Close nothing.

    rescue_audit.py --app FOLDER --folder WAITING
    rescue_audit.py --app FOLDER --folder WAITING --address http://localhost:8000 \
        --plan plan.json

It looks for keys, asks the registries about the packages, and tries who can open
what. That last part needs a copy of the app that runs on this computer. The list
goes to docs/goblin/LEAKS.md in the waiting folder, and the same facts to
audit.json. Exit codes: 0 done, 1 something couldn't be read or isn't allowed,
2 wrong command.
"""

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path

from goblin.rescue.checks.access import Copy, check_access
from goblin.rescue.checks.keys import check_keys
from goblin.rescue.checks.leaks import write_data, write_page
from goblin.rescue.checks.packages import check_packages
from goblin.rescue.checks.plan import read_plan
from goblin.rescue.checks.result import Result, join
from goblin.rescue.files import App, read_app
from goblin.rescue.parts import Places, draw_map
from goblin.safety.registries import REGISTRIES, Fetch, fetch_json
from goblin.state.look import PLANNING_FOLDER

INSIDE = (
    "Keep the list outside the app's folder. It says where the holes are, and the "
    "app's repo may be public."
)
NOT_TRIED = (
    "Nobody tried who can open the tables, because no copy of the app was running here."
)


def audit(options: argparse.Namespace, fetch: Fetch) -> Result:
    """Run every check, and put what they found together."""
    app = read_app(options.app)
    found = draw_map(app)
    return join(
        Result(checked=list(name_checks(app, found.packages))),
        check_keys(app, options.app),
        try_copy(options.address, options.plan, found.tables),
        check_packages(app, found.packages, fetch),
        Result(unsure=[f"Not looked at: {what}." for what in found.unread]),
    )


def try_copy(address: str | None, plan: Path | None, tables: Places) -> Result:
    """Try who can open what on the copy, or say that nobody did."""
    if not address or not plan:
        return Result(unsure=[NOT_TRIED])
    wanted = read_plan(plan.read_text(encoding="utf-8"))
    result = check_access(Copy(address, wanted), wanted, tables)
    tables_tried = _count(len(wanted.tables), "table")
    records = _count(len(wanted.records), "record")
    admin = _count(len(wanted.admin), "admin request")
    result.checked.append(
        f"Who can open {tables_tried}, {records} and {admin}, on a copy with made-up "
        "data."
    )
    return result


def _count(number: int, thing: str) -> str:
    """Write a number of things the way a person would, like 1 table or 2 tables."""
    return f"{number} {thing}{'' if number == 1 else 's'}"


def name_checks(app: App, packages: dict[str, Places]) -> Iterator[str]:
    """Say what was looked at in the code, so nobody takes the rest for checked."""
    past = ", in their history" if app.history else ""
    files = _count(len(app.names), "file")
    yield f"Keys, in {files}{past} and in what visitors download."
    for registry, places in packages.items():
        if places:
            yield (
                f"{_count(len(places), 'package')} from {REGISTRIES[registry].label}: "
                "whether each one exists, its name, its license and its published "
                "holes."
            )


def build_parser() -> argparse.ArgumentParser:
    """Describe the command."""
    parser = argparse.ArgumentParser(
        description="List what's exposed in a half-built app. Closes nothing."
    )
    parser.add_argument("--app", type=Path, required=True, help="the app's code")
    parser.add_argument(
        "--folder", type=Path, required=True, help="where the app's plan waits"
    )
    parser.add_argument(
        "--address", help="the copy on this computer that the owner said to try"
    )
    parser.add_argument("--plan", type=Path, help="what to try on the copy, as JSON")
    return parser


def main(argv: list[str] | None = None, fetch: Fetch = fetch_json) -> int:
    """Print the list and save it, or say why there's none."""
    parser = build_parser()
    options = parser.parse_args(argv)
    if bool(options.address) != bool(options.plan):
        parser.error("--address and --plan go together")
    if options.folder.resolve().is_relative_to(options.app.resolve()):
        print(INSIDE, file=sys.stderr)
        return 1
    try:
        result = audit(options, fetch)
        page = write_page(result)
        home = options.folder / PLANNING_FOLDER
        home.mkdir(parents=True, exist_ok=True)
        (home / "LEAKS.md").write_text(page, encoding="utf-8")
        (home / "audit.json").write_text(write_data(result), encoding="utf-8")
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(page, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
