"""Ask once how often to fix what scans find, and say when a fix may start.

    ask --folder APP                       the question, or the answer they gave
    save --folder APP --message ID --from chat [--every WEEKS] [--day DAY]
         [--serious-waits]                 when the person answers
    due SEVERITY [--hole] --folder APP     the day a fix may start

Exit codes: 0 done, 1 there's no answer to go by, and why, 2 wrong command.
"""

import argparse
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from goblin.approvals.source import Source
from goblin.scans.finding import SEVERITIES
from goblin.scans.schedule import (
    DAYS,
    DEFAULT,
    QUESTION,
    RHYTHMS,
    Schedule,
    ScheduleError,
    read_schedule,
    save_schedule,
    starting,
)


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Ask once how often to fix what scans find."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    asking = commands.add_parser("ask", help="the question, unless it was answered")
    saving = commands.add_parser("save", help="write down what the person chose")
    due = commands.add_parser("due", help="the day when a fix may start")
    for command in (asking, saving, due):
        command.add_argument("--folder", type=Path, required=True, metavar="APP")
    saving.add_argument("--message", required=True, help="its id, or its time")
    saving.add_argument(
        "--from",
        dest="source",
        type=Source,
        required=True,
        help="where you read it. Only the person's own message in chat counts.",
    )
    saving.add_argument("--every", type=int, choices=RHYTHMS, default=DEFAULT.weeks)
    saving.add_argument("--day", choices=DAYS, default="Tuesday")
    saving.add_argument(
        "--serious-waits",
        action="store_true",
        help="serious holes wait for that day too",
    )
    due.add_argument("severity", choices=SEVERITIES)
    due.add_argument("--hole", action="store_true", help="someone could misuse it")
    return parser


def run(options: argparse.Namespace, today: date) -> str:
    """Run one command and return what to print."""
    if options.command == "save":
        chosen = Schedule(
            first=starting(options.day, today),
            weeks=options.every,
            serious_at_once=not options.serious_waits,
        )
        save_schedule(options.folder, chosen, options.message, options.source)
        return f"Saved. {chosen.text}"
    answer = read_schedule(options.folder)
    if options.command == "ask":
        return f"Don't ask again. {answer.text}" if answer else QUESTION
    day = (answer or DEFAULT).due(options.severity, today, hole=options.hole)
    if day == today:
        return "Today. It still needs the person's yes."
    return f"{DAYS[day.weekday()]}, {day}. Leave it until then."


def main(argv: list[str] | None = None, today: date | None = None) -> int:
    """Run one command, or say why there's no answer to go by."""
    options = build_parser().parse_args(argv)
    try:
        print(run(options, today or datetime.now(UTC).date()))
    except (ScheduleError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
