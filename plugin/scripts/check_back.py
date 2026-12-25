"""Keep the day the person picked to look back at their app, and ask on that day.

    save --folder APP --on 2027-03-25 --worth-file FILE --message ID --from chat
                                    keep what would make it worth more, and the day
    ask --folder APP                print the question, once the day has come
    answer keep-going|leave-it|shut-it-down --folder APP --message ID --from chat
                                    keep what they decided

Give --today with the date where the person is, when it differs from the one here.

Exit codes: 0 done. 1 it wasn't, and why. 2 wrong command. 3 the day hasn't come.
"""

import argparse
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.github.commands import text_from
from goblin.own_use.check_back import (
    KEEP,
    LEAVE,
    SHUT,
    LookBackError,
    find_question,
    next_day,
    save_answer,
    save_day,
)

DONE, FAILED, TOO_EARLY = 0, 1, 3
THEN = {
    KEEP: "Ask what they want next, and plan it from the decision sheet on, like any "
    "new feature. Offer to pick another day to look back.",
    LEAVE: "Build nothing new. The app stays online, it goes on costing what it costs, "
    "and the scans go on. Offer to pick another day to look back.",
    SHUT: "Pause the app with the app-status skill, so nothing new gets built. Then "
    "follow the page on looking back: what people saved comes first, and taking the "
    "app offline is the person's own step.",
}


def run_save(options: argparse.Namespace) -> tuple[int, str]:
    """Keep the day and their words."""
    yes = Yes(options.message, options.source)
    path, replaced = save_day(
        options.folder, options.on, options.worth, yes, options.today
    )
    instead = f" It replaces {replaced} and their words then." if replaced else ""
    return DONE, (
        f"Wrote {path.name}.{instead} Send it in a pull request, and set a reminder "
        f"for {options.on}."
    )


def run_ask(options: argparse.Namespace) -> tuple[int, str]:
    """Print the question, or say when it's due."""
    question = find_question(options.folder, options.today)
    if question is None:
        return TOO_EARLY, f"The day they picked is {next_day(options.folder)}."
    return DONE, question


def run_answer(options: argparse.Namespace) -> tuple[int, str]:
    """Keep their answer, and say what it means."""
    yes = Yes(options.message, options.source)
    path = save_answer(options.folder, options.choice, yes, options.today)
    return DONE, f"Wrote {path.name}. {THEN[options.choice]}"


def day(text: str) -> date:
    """Accept a day like 2027-03-25."""
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError("write the day like 2027-03-25") from error


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Look back at an app on a day the person picked."
    )
    commands = parser.add_subparsers(required=True)
    saving = commands.add_parser("save", help="keep their words and the day")
    saving.set_defaults(run=run_save)
    saving.add_argument("--on", type=day, required=True, help="like 2027-03-25")
    saving.add_argument(
        "--worth-file",
        dest="worth",
        type=text_from,
        required=True,
        metavar="FILE",
        help="what would make the app worth more, word for word, or - for standard "
        "input",
    )
    asking = commands.add_parser("ask", help="print the question on its day")
    asking.set_defaults(run=run_ask)
    answering = commands.add_parser("answer", help="keep what they decided")
    answering.set_defaults(run=run_answer)
    answering.add_argument("choice", choices=THEN)
    for command in (saving, asking, answering):
        command.add_argument(
            "--folder", type=Path, required=True, help="a clone of the app's repo"
        )
        command.add_argument("--today", type=day, default=datetime.now(UTC).date())
    for command in (saving, answering):
        command.add_argument("--message", required=True, help="its id, or its time")
        command.add_argument(
            "--from",
            dest="source",
            type=Source,
            required=True,
            help="where you read it. Only the person's own message in chat counts.",
        )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why it wasn't done."""
    options = build_parser().parse_args(argv)
    try:
        code, words = options.run(options)
    except (ApprovalError, LookBackError, OSError) as error:
        print(error, file=sys.stderr)
        return FAILED
    print(words)
    return int(code)


if __name__ == "__main__":
    sys.exit(main())
