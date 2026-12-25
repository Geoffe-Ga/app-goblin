"""Keep the answers to a decision sheet with the app they're about.

    apply --folder APP --block FILE   save a pasted block of answers
    ready --folder APP --issue FILE   say whether work on an issue can start
    settle --folder APP --decision ID --choice ID   save an answer from the chat
      Both take --message ID --from chat, which makes that message their yes.
    add-default --folder APP ...      list a choice the goblin made by itself
    change-default --folder APP ...   change one, and say what to ask again
    defaults --folder APP             check that the list holds the spec's ones

APP is the app's repo, or the folder where its planning files wait. The sheet's
source is docs/goblin/decisions/<sheet>.json in it.

Exit codes: 0 done, 1 stopped, and why, 2 wrong command.
"""

import argparse
import sys
from pathlib import Path

from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.decide.agreed import has_seen_the_rest, keep_yes
from goblin.decide.block import Answers, describe, find_sheet_id, read_block
from goblin.decide.defaults import Default, find_unlisted, load_defaults
from goblin.decide.own_choices import add_default, change_default
from goblin.decide.page import decisions_path
from goblin.decide.record import save
from goblin.decide.sheet import DecisionsError, Sheet, read_sheet
from goblin.decide.unsettled import check_issue, list_decisions, settle

NO_SOURCE = "Say where you read the message, with --from."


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
    adding = commands.add_parser(
        "add-default", help="list a choice you made that wasn't worth a question"
    )
    changing = commands.add_parser(
        "change-default", help="save another choice, and see what to ask again"
    )
    listing = commands.add_parser(
        "defaults", help="show those choices, and any that the spec uses unlisted"
    )
    for command in (applying, checking, settling, adding, changing, listing):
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
    for command in (applying, settling):
        command.add_argument(
            "--message", help="the id or time of the message that they answered in"
        )
        command.add_argument(
            "--from",
            dest="source",
            type=Source,
            help="where you read it. Only the person's own message in chat counts",
        )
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
    describe_default(adding, changing)
    listing.set_defaults(run=run_defaults)
    return parser


def one_line(text: str) -> str:
    """Put words on one line, so they can't pass for a part of the page."""
    return " ".join(text.split())


def describe_default(
    adding: argparse.ArgumentParser, changing: argparse.ArgumentParser
) -> None:
    """Describe the two commands that write a choice of the goblin's own."""
    for command in (adding, changing):
        command.add_argument("--id", required=True, help="a short name, like hosting")
        command.add_argument(
            "--choice", type=one_line, required=True, help="what was chosen"
        )
        command.add_argument(
            "--reason", type=one_line, required=True, help="why, in a sentence"
        )
    adding.add_argument(
        "--title", type=one_line, required=True, help="what the choice is about"
    )
    adding.add_argument(
        "--change",
        type=one_line,
        required=True,
        help="how to change it, and what that takes",
    )
    adding.add_argument(
        "--matters-for",
        action="append",
        default=[],
        metavar="NAME",
        help="the ID of a decision or of a feature in the spec that rests on it",
    )
    adding.set_defaults(run=run_add_default)
    changing.set_defaults(run=run_change_default)


def run_apply(options: argparse.Namespace) -> str:
    """Save a pasted block, and return what to tell the person."""
    text = options.block.read_bytes().decode("utf-8")
    sheet = read_sheet(options.folder, find_sheet_id(text))
    answers = read_block(text, sheet)
    yes = read_yes(options)
    seen = yes is not None and has_seen_the_rest(options.folder, sheet.id)
    changes = save(options.folder, sheet, answers)
    picked = any(each.choice for each in answers.answers)
    waiting = [
        f"{each.decision.title}: {each.changed}"
        for each in list_decisions(options.folder)
        if each.changed and each.sheet.id == sheet.id
    ]
    return "\n".join(
        (
            report(decisions_path(options.folder), sheet, answers, changes),
            *say(
                "The same answer as before doesn't show that they know what changed "
                "since. Ask them, and save what they say with settle:",
                waiting,
            ),
            keep_yes(options.folder, yes, seen=seen, picked=picked),
        )
    )


def read_yes(options: argparse.Namespace) -> Yes | None:
    """Return the message that they answered in, if it was named.

    Raises:
        ApprovalError: Someone else could have written it, so nothing is saved.
    """
    if options.message is None:
        return None
    if options.source is None:
        raise ApprovalError(NO_SOURCE)
    return Yes(options.message, options.source)


def run_ready(options: argparse.Namespace) -> str:
    """Say whether work on an issue can start."""
    return check_issue(options.folder, options.issue.read_text(encoding="utf-8"))


def run_settle(options: argparse.Namespace) -> str:
    """Save one answer that the person gave in the chat."""
    yes = read_yes(options)
    seen = yes is not None and has_seen_the_rest(options.folder)
    settled = settle(
        options.folder,
        options.decision,
        options.choice,
        other=options.other,
        note=options.note,
    )
    chosen = describe(settled.answer, settled.decision)
    agreed = keep_yes(options.folder, yes, seen=seen, picked=True)
    return f"Settled. {settled.decision.title}: {chosen}\n{agreed}"


def run_add_default(options: argparse.Namespace) -> str:
    """List a choice that the goblin made by itself."""
    default = Default(
        id=options.id,
        title=options.title,
        choice=options.choice,
        reason=options.reason,
        change=options.change,
        matters_for=tuple(options.matters_for),
    )
    return add_default(options.folder, default)


def run_change_default(options: argparse.Namespace) -> str:
    """Save another choice in place of the goblin's own."""
    return change_default(options.folder, options.id, options.choice, options.reason)


def run_defaults(options: argparse.Namespace) -> str:
    """Show the goblin's own choices, or stop if the spec uses one that's not there."""
    listed = load_defaults(options.folder)
    if unlisted := find_unlisted(options.folder, listed):
        raise DecisionsError(
            f"SPEC.md rests on choices that aren't listed: {', '.join(unlisted)}. "
            "Add each one with add-default."
        )
    lines = [f"- {each.title} ({each.id}): {each.choice}" for each in listed]
    return "\n".join(lines) or "The goblin made no choice by itself yet."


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
    return "\n".join(line for part in parts.items() for line in say(*part))


def say(title: str, lines: list[str]) -> list[str]:
    """Return a title and a list under it, or nothing when the list is empty."""
    return [title, *(f"- {line}" for line in lines)] if lines else []


def main(arguments: list[str] | None = None) -> int:
    """Run one command, or say why nothing was saved."""
    options = build_parser().parse_args(arguments)
    try:
        print(options.run(options))
    except (ApprovalError, DecisionsError, OSError, UnicodeDecodeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
