"""Keep the answers to a decision sheet with the app they're about.

    apply --folder APP --block FILE   save a pasted block of answers
    ready --folder APP --issue FILE   say whether work on an issue can start
    settle --folder APP --decision ID --choice ID   save an answer from the chat

APP is the app's repo, or the folder where its planning files wait. The sheet's
source is docs/goblin/decisions/<sheet>.json in it.

Exit codes: 0 done, 1 stopped, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.decide.block import Answers, describe, find_sheet_id, read_block
from goblin.decide.page import decisions_path
from goblin.decide.record import save
from goblin.decide.sheet import DecisionsError, Sheet, read_sheet
from goblin.decide.unsettled import check_issue, settle


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands."""
    parser = argparse.ArgumentParser(
        description="Keep the answers to a decision sheet with the app."
    )
    commands = parser.add_subparsers(required=True)
    applying = commands.add_parser(
        "apply", help="save a pasted block of answers in DECISIONS.md"
    )
    checking = commands.add_parser(
        "ready", help="stop work that depends on a choice nobody made yet"
    )
    settling = commands.add_parser(
        "settle", help="save what the person chose in their own message in the chat"
    )
    for command in (applying, checking, settling):
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's repo or folder"
        )
    applying.add_argument(
        "--block",
        type=Path,
        required=True,
        help="a file with what the person pasted, exactly as it came",
    )
    applying.set_defaults(run=run_apply)
    checking.add_argument(
        "--issue", type=Path, required=True, help="a file with the issue's text"
    )
    checking.set_defaults(run=run_ready)
    settling.add_argument("--decision", required=True, help="its ID on the sheet")
    settling.add_argument(
        "--choice", action="append", default=[], help="an option's ID on the sheet"
    )
    settling.add_argument("--other", default="", help="an answer of their own")
    settling.add_argument("--note", default="", help="what they said about it")
    settling.set_defaults(run=run_settle)
    return parser


def run_apply(options: argparse.Namespace) -> str:
    """Save a pasted block, and return what to tell the person."""
    text = options.block.read_bytes().decode("utf-8")
    sheet = read_sheet(options.folder, find_sheet_id(text))
    answers = read_block(text, sheet)
    changes = save(options.folder, sheet, answers)
    return report(decisions_path(options.folder), sheet, answers, changes)


def run_ready(options: argparse.Namespace) -> str:
    """Say whether work on an issue can start."""
    return check_issue(options.folder, options.issue.read_text(encoding="utf-8"))


def run_settle(options: argparse.Namespace) -> str:
    """Save one answer that the person gave in the chat."""
    settled = settle(
        options.folder,
        options.decision,
        options.choice,
        other=options.other,
        note=options.note,
    )
    chosen = describe(settled.answer, settled.decision)
    return f"Settled. {settled.decision.title}: {chosen}"


def report(page: Path, sheet: Sheet, answers: Answers, changes: list[str]) -> str:
    """Say what was saved, and what still needs someone to read it."""
    pairs = list(zip(answers.answers, sheet.decisions, strict=True))
    parts = {
        f"Saved in {page}:": [
            f"{decision.title}: {describe(answer, decision)}"
            for answer, decision in pairs
        ],
        "Changed since the last time:": changes,
        "The list and the data hold different notes here. Both are saved, so ask "
        "which one they mean:": [
            decision.title
            for answer, decision in pairs
            if answer.id in answers.unsure_notes
        ],
        "Not settled yet. Use the pick for now, and run the ready command before each "
        "issue:": [
            decision.title for answer, decision in pairs if not answer.is_settled
        ],
        "They wrote this too, and it isn't saved anywhere yet:": [
            f"Line {line}: {words}" for line, words in answers.rest
        ],
    }
    return "\n".join(
        "\n".join([title, *(f"- {line}" for line in lines)])
        for title, lines in parts.items()
        if lines
    )


def main(arguments: list[str] | None = None) -> int:
    """Run one command, or say why nothing was saved."""
    options = build_parser().parse_args(arguments)
    try:
        print(options.run(options))
    except (DecisionsError, OSError, UnicodeDecodeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
