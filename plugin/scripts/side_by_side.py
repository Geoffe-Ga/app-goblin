"""Let real people settle a design choice, by showing half of them another version.

    plan    write the page that says what people get, what's counted and for how long
    start   put the test in the app, after the person's yes to that page
    read    add what the app's log says, and say what the test shows so far
    stop    take it out again, so that everyone gets today's version

It works on an app that "deploy.py launch" opened to real people, and on one page.
Send what start and stop change in a pull request, like any other change.

Exit codes: 0 done, 1 not done, and why, 2 wrong command.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

from goblin.approvals.source import ApprovalError
from goblin.deploy.record import RecordError
from goblin.design.ab import (
    Plan,
    TrialError,
    read_trial,
    save_trial,
    start,
    stop,
    write_plan,
)
from goblin.design.ab_result import add_log, read_result
from goblin.safety.secrets import GitError

ASK = "Show the person {}, whole, and ask for their yes."
SEND = "Run the app's own checks, then send these in a pull request."


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Show two versions of a page to the people who use a live app."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    planning = commands.add_parser("plan", help="write the page for the person's yes")
    planning.add_argument("--name", required=True, help="a short one, like big-button")
    planning.add_argument("--page", required=True, help="where it is, like /")
    planning.add_argument("--today", required=True, help="what the page looks like now")
    planning.add_argument("--new", required=True, help="what the other half gets")
    planning.add_argument(
        "--goal", required=True, help='what people should do, like "book a visit"'
    )
    planning.add_argument(
        "--counts", required=True, help='the request it ends in, like "POST /bookings"'
    )
    planning.add_argument(
        "--now", type=float, required=True, help="how many in 100 do it today"
    )
    planning.add_argument(
        "--hoped",
        type=float,
        required=True,
        help="the smallest number in 100 that would be worth the change",
    )
    planning.add_argument(
        "--a-week", type=int, help="how many people open the page in a week"
    )
    planning.set_defaults(run=run_plan)
    starting = commands.add_parser("start", help="put the test in the app")
    starting.add_argument(
        "--message", required=True, help="the id or time of the person's yes"
    )
    starting.set_defaults(run=run_start)
    reading = commands.add_parser("read", help="say what the test shows so far")
    reading.add_argument(
        "--log",
        type=Path,
        action="append",
        default=[],
        help="a file with the app's log, to add its numbers first",
    )
    reading.set_defaults(run=run_read)
    stopping = commands.add_parser("stop", help="take the test out of the app")
    stopping.set_defaults(run=run_stop)
    for command in (planning, starting, reading, stopping):
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's folder"
        )
    for command in (starting, reading, stopping):
        command.add_argument(
            "--date",
            type=date.fromisoformat,
            required=True,
            help="today, like 2026-12-24",
        )
    return parser


def run_plan(options: argparse.Namespace) -> list[str]:
    """Write the plan, and say what comes next."""
    plan = Plan(
        name=options.name,
        page=options.page,
        today=options.today,
        new=options.new,
        goal=options.goal,
        counts=options.counts,
        now=options.now,
        hoped=options.hoped,
        a_week=options.a_week,
    )
    return [ASK.format(write_plan(options.folder, plan))]


def run_start(options: argparse.Namespace) -> list[str]:
    """Start the test, and name what changed."""
    written = start(options.folder, options.message, options.date)
    return [*(f"Wrote {name}" for name in written), SEND]


def run_read(options: argparse.Namespace) -> list[str]:
    """Keep the numbers from the logs, then say what they show."""
    trial = read_trial(options.folder)
    for log in options.log:
        trial = add_log(trial, log.read_text(encoding="utf-8", errors="replace"))
    if options.log:
        save_trial(options.folder, trial)
    return read_result(trial, options.date)


def run_stop(options: argparse.Namespace) -> list[str]:
    """Stop the test, and name what changed."""
    changed = stop(options.folder, options.date)
    return [
        *(f"Took the test out of {name}" for name in changed),
        "Take out the styles of the version that lost, too.",
        SEND,
    ]


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why it can't be done."""
    options = build_parser().parse_args(argv)
    try:
        lines = options.run(options)
    except (ApprovalError, GitError, RecordError, TrialError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print(*lines, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
