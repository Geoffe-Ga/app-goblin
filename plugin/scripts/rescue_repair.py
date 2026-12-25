"""Close the leaks of a half-built app without breaking it for the people who use it.

    rescue_repair.py record --app FOLDER --plan plan.json --folder WAITING \
        --backup FILE.zip
    rescue_repair.py check --app FOLDER

`record` writes what the app does today into its tests, once the backup is proved.
A hole goes into holes.json in the waiting folder, and never into the app. `check`
says what the app does differently since then. Both start a copy of the app on this
computer, with the made-up data that the plan names.

Exit codes: 0 done, or nothing changed. 1 not done, or something changed, and why.
2 wrong command.
"""

import argparse
import json
import sys
from pathlib import Path

from goblin.rescue.backup import BackupError, prove
from goblin.rescue.checks.plan import PlanError
from goblin.rescue.repair import behavior
from goblin.rescue.repair.behavior import HOME, BehaviorError, Found
from goblin.rescue.repair.replay import CopyError
from goblin.state.look import PLANNING_FOLDER

HOLES = "holes.json"
INSIDE = (
    "Keep the waiting folder outside the app's folder. What goes in there says where "
    "the holes are, and the app's repo may be public."
)
SAME = "The app does what it did before."
DIFFERENT = "The app does something else than before:"


class NotReadyError(Exception):
    """The app can't be changed yet. The message says why."""


def prove_backup(backup: Path) -> None:
    """Stop unless the backup is whole today.

    Raises:
        NotReadyError: It isn't, so nothing in the app may change.
        BackupError: It's damaged, or no backup at all.
    """
    if not (report := prove(backup)).passed:
        raise NotReadyError(report.text)


def run_record(options: argparse.Namespace) -> str:
    """Write down what the app does today, and what it shouldn't do."""
    if options.folder.resolve().is_relative_to(options.app.resolve()):
        raise NotReadyError(INSIDE)
    prove_backup(options.backup)
    found = behavior.record(options.app, options.plan.read_text(encoding="utf-8"))
    home = options.folder / PLANNING_FOLDER
    home.mkdir(parents=True, exist_ok=True)
    holes = [
        {"who": hole.who, "request": str(hole.request), "what": what}
        for hole, what in found.holes.items()
    ]
    (home / HOLES).write_text(json.dumps(holes, indent=2) + "\n", encoding="utf-8")
    return describe(found)


def describe(found: Found) -> str:
    """Say what was written down, and what wasn't."""
    lines = [f"What the app does today is in {HOME}, and it can be checked any time."]
    if found.holes:
        lines += [
            "",
            f"These are holes, so they're in {HOLES} and not in the app:",
            *(f"- {hole}" for hole in found.holes),
        ]
    if found.unsure:
        lines += ["", "Not settled:", *(f"- {words}" for words in found.unsure)]
    return "\n".join(lines)


def run_check(options: argparse.Namespace) -> str:
    """Say whether the app still does what it did."""
    if changes := behavior.check(options.app):
        raise NotReadyError("\n- ".join([DIFFERENT, *changes]))
    return SAME


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Close the leaks of a half-built app without breaking it."
    )
    commands = parser.add_subparsers(required=True)
    recording = commands.add_parser("record", help="write down what the app does")
    recording.add_argument("--plan", type=Path, required=True, help="what to try")
    recording.add_argument(
        "--folder", type=Path, required=True, help="where the app's plan waits"
    )
    recording.add_argument(
        "--backup", type=Path, required=True, help="the backup, which gets proved first"
    )
    recording.set_defaults(run=run_record)
    checking = commands.add_parser("check", help="say what the app does differently")
    checking.set_defaults(run=run_check)
    for command in (recording, checking):
        command.add_argument("--app", type=Path, required=True, help="the app's code")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why it stopped."""
    options = build_parser().parse_args(argv)
    try:
        print(options.run(options))
    except (
        BackupError,
        BehaviorError,
        CopyError,
        NotReadyError,
        PlanError,
        OSError,
        UnicodeError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
