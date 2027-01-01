"""Keep what a person says about their app, and what they agreed to.

    idea      add their words and a short summary to IDEA.md
    question  keep the one you're about to ask, or say where the questions stand
    playback  put the answers in IDEA.md, for the person to check
    yes       store which message agreed to them, and open the next step
    advice    say whether real people's data may go in, before the app goes live
    document  show what a document says, and prove which line an answer is from
    voice     tidy a transcript, and name what may have been heard wrong

Their words are only ever added to, and new ones make an earlier yes void. They
come from a file and not from the command line, so no shell can change them. The
answers are the one part that a play-back writes again.

Exit codes: 0 done, or yes, 1 it stopped, and why, 2 wrong command, 3 from advice
when the interview isn't agreed to yet, so real people's data still waits.
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from goblin.approvals.source import ApprovalError, Source, Yes
from goblin.approvals.store import ask, check, record
from goblin.interview.answers import (
    GUESS,
    AnswersError,
    close,
    play_back,
    read_answers,
    reopen,
)
from goblin.interview.documents import (
    DocumentError,
    check_found,
    describe,
    read_document,
    show,
)
from goblin.interview.progress import (
    drop_question,
    find_question,
    keep_question,
    say_what_comes_next,
)
from goblin.interview.sources import (
    WRITTEN,
    Kind,
    SourceError,
    ask_about_clashes,
    check_said,
    title,
)
from goblin.interview.voice import VoiceError, listen, write_out
from goblin.state.look import ANSWERS, PLANNING_FOLDER, SENSITIVE, WAITS

TITLE = b"# The idea\n"
STEP = "interview"

# Six topics and the sensitive data still fit on a phone.
MOST_LINES = 7
# What a yes rests on most, so it's shown however long the list gets.
CORE = ("What it must do first", "What it must never do")
AS_THEY_ARE = "Show the person these lines as they are. Then wait."
TOO_LONG = (
    "All {all} lines are too long for one message. Show these {shown} as they are: "
    "what it does first and never does, the guesses, and the sensitive data if "
    "there is any. Attach IDEA.md, say that "
    "the other {rest} are in there under the last heading, and that their yes covers "
    "every line. Then wait."
)
KEEP_BACK = "\nFor you, and not for the message:"

STILL_WAITS = "The answers in IDEA.md wait for a yes. Play them back first."
NOT_DONE = "The interview isn't done, so nobody knows yet what the app would hold."
NO_ADVICE = (
    "No real person's data goes in yet. The app would hold sensitive data, and "
    "they haven't had the advice. Made-up people are fine until then."
)


NOT_AGREED = 3


class IdeaError(Exception):
    """The idea can't be written down as it was asked. Nothing was added."""


class NotAgreedError(IdeaError):
    """The interview comes first, so this says nothing about the data yet."""


def build_parser() -> argparse.ArgumentParser:
    """Describe every command."""
    parser = argparse.ArgumentParser(
        description="Keep what a person says about their app, and what they agreed to."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    idea = commands.add_parser("idea", help="add their words to IDEA.md")
    question = commands.add_parser("question", help="keep one, or find the next")
    playback = commands.add_parser("playback", help="write the answers to check")
    agreed = commands.add_parser("yes", help="store which message said yes")
    advice = commands.add_parser("advice", help="ask before the app goes live")
    for command in (idea, question, playback, agreed, advice):
        command.add_argument(
            "--folder", type=Path, required=True, help="the app's folder"
        )
    idea.add_argument(
        "--words", type=Path, required=True, help="a file with exactly what they said"
    )
    idea.add_argument(
        "--summary", type=Path, required=True, help="a file with a sentence or two"
    )
    idea.add_argument(
        "--asked", type=Path, help="a file with the question these words answer"
    )
    idea.add_argument(
        "--from",
        dest="kind",
        type=Kind,
        default=Kind.CHAT,
        help="where the words are from: chat (default), voice, document or picture",
    )
    idea.add_argument(
        "--name", help="what they call the document or picture, like plan.pdf"
    )
    idea.add_argument(
        "--date",
        type=date.fromisoformat,
        required=True,
        help="the day they said it, like 2026-12-24",
    )
    question.add_argument(
        "--send", type=Path, help="a file with the question you're about to ask"
    )
    playback.add_argument(
        "--answers", type=Path, required=True, help="a JSON file with every answer"
    )
    agreed.add_argument("--message", required=True, help="its id, or its time")
    agreed.add_argument(
        "--from",
        dest="source",
        type=Source,
        required=True,
        help="where you read it. Only the person's own message in chat counts.",
    )
    add_document_command(commands)
    voice = commands.add_parser("voice", help="tidy what they said out loud")
    voice.add_argument(
        "--file", type=Path, required=True, help="the transcript, as it came"
    )
    return parser


def add_document_command(commands: Any) -> None:
    """Describe the command that reads a document. It writes nothing."""
    document = commands.add_parser("document", help="read a document they shared")
    document.add_argument(
        "--file", type=Path, required=True, help="the document, as plain text"
    )
    document.add_argument(
        "--name", help="what the person calls it, like plan.pdf (default: the file)"
    )
    document.add_argument(
        "--found", type=Path, help="a JSON file with the answers you found in it"
    )


def idea_file(folder: Path) -> Path:
    """Return where an app's idea belongs, whether or not it's there yet.

    Raises:
        IdeaError: The folder isn't there, or a link leads out of it.
    """
    if not folder.is_dir():
        raise IdeaError(f"{folder} isn't a folder. Nothing was added.")
    kept = folder / PLANNING_FOLDER
    # A plan can lie loose in its folder. A new docs/goblin would hide it.
    loose = any((folder / name).is_file() for name in ("IDEA.md", "DECISIONS.md"))
    path = (folder if loose and not kept.is_dir() else kept) / "IDEA.md"
    if path.resolve() != folder.resolve() / path.relative_to(folder):
        raise IdeaError(f"{path} is behind a link. Nothing was added.")
    return path


def read_input(path: Path) -> bytes:
    """Return what a file holds.

    Raises:
        IdeaError: There's nothing in it.
        OSError: It can't be read.
    """
    held = path.read_bytes()
    if not held.strip():
        raise IdeaError(f"{path} is empty. Nothing was added.")
    return held


def quote(words: bytes) -> bytes:
    """Put a quote mark in front of each line, and leave it alone after that.

    A line break at the very end closes the last line. It doesn't start another.
    """
    lines = words.removesuffix(b"\n").split(b"\n")
    return b"".join(b"> " + line + b"\n" for line in lines)


def entry(
    words: bytes,
    summary: bytes,
    said_on: date,
    asked: bytes | None = None,
    above: str = WRITTEN,
) -> bytes:
    """Return one dated part of the idea file.

    The questions and the words are quoted, and the summary becomes one line.
    So none of them can bring a heading in.
    """
    heading = f"## {said_on:%B} {said_on.day}, {said_on.year}\n".encode()
    in_short = b"**In short:** " + b" ".join(summary.split()) + b"\n"
    questions = (b"**App Goblin asked:**\n", quote(asked)) if asked else ()
    said = (f"**{above}:**\n".encode(), quote(words))
    return b"\n".join((heading, in_short, *questions, *said))


def add_to(path: Path, part: bytes) -> None:
    """Add a part to the end of the idea file, and start the file if need be."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as idea:
        idea.seek(0)
        held = idea.read()
        before = TITLE if not held else b"" if held.endswith(b"\n") else b"\n"
        idea.write(before + b"\n" + part)


def add_words(options: argparse.Namespace) -> str:
    """Add the person's words to the idea, and say where they are.

    New words can change what was agreed, so the answers wait for a yes again.
    """
    above = title(options.kind, options.name)
    path = idea_file(options.folder)
    words, summary = read_input(options.words), read_input(options.summary)
    asked = read_input(options.asked) if options.asked else None
    added = f"Added to {path}"
    if path.is_file() and (held := read_idea(path)) != (waiting := reopen(held)):
        write_idea(path, waiting)
        added += "\nThe answers in it wait for a yes again. Play them back."
    add_to(path, entry(words, summary, options.date, asked, above))
    if asked:
        drop_question(path)
        added += f"\n{say_what_comes_next(read_idea(path))}"
    return added


def handle_a_question(options: argparse.Namespace) -> str:
    """Keep the question that goes out now, or say where the questions stand."""
    path = plan_file(options.folder)
    if options.send:
        return keep_question(path, read_idea(path), read_input(options.send))
    return find_question(path, read_idea(path))


def plan_file(folder: Path) -> Path:
    """Return the idea file, in the one place where a yes can cover it.

    Raises:
        IdeaError: It isn't there.
    """
    path = idea_file(folder)
    if path.parent == folder:
        raise IdeaError(
            f"The plan lies loose in {folder}. Move its files to {PLANNING_FOLDER} "
            "in there first. Nothing was changed."
        )
    if not path.is_file():
        raise IdeaError(f"There's no idea in {folder} yet. Nothing was changed.")
    return path


def read_idea(path: Path) -> str:
    """Read the idea so that writing it back changes no byte of it."""
    return path.read_bytes().decode("utf-8", errors="surrogateescape")


def write_idea(path: Path, idea: str) -> None:
    """Replace the idea in one move, so a cut-off write can't damage it."""
    draft = path.with_name("IDEA.md.new")
    draft.unlink(missing_ok=True)
    with draft.open("xb") as file:
        file.write(idea.encode("utf-8", errors="surrogateescape"))
    draft.replace(path)


def read_json(path: Path) -> Any:
    """Return what a JSON file holds.

    Raises:
        AnswersError: It isn't JSON.
        OSError: It can't be read.
    """
    try:
        return json.loads(path.read_bytes())
    except ValueError as error:
        raise AnswersError(f"{path} isn't JSON: {error}.") from error


def play_answers_back(options: argparse.Namespace) -> str:
    """Write the answers, note their version, and return what to show."""
    path = plan_file(options.folder)
    answers = read_answers(read_json(options.answers))
    held = read_idea(path)
    rest_on = [(each.topic, each.sources) for each in answers]
    check_said(held, rest_on)
    ask_about_clashes(rest_on)
    idea, lines = play_back(held, answers)
    write_idea(path, idea)
    drop_question(path)
    ask(options.folder, STEP)
    return write_play_back(lines)


def write_play_back(lines: str) -> str:
    """Say what to show: every line, or what needs their eyes most when it's long."""
    every = lines.splitlines()
    guesses = any(GUESS in line or SENSITIVE.match(line) for line in every)
    if len(every) <= MOST_LINES or not guesses:
        return f"{AS_THEY_ARE}\n\n{lines}"
    first = [line for line in every if _needs_their_eyes(line)]
    rest = [line for line in every if line not in first]
    told = TOO_LONG.format(all=len(every), shown=len(first), rest=len(rest))
    return "\n".join((told, "", *first, KEEP_BACK, "", *rest))


def _needs_their_eyes(line: str) -> bool:
    """Say whether a line holds the core of the app, a guess or a risk."""
    core = any(f". {topic}:**" in line for topic in CORE)
    return core or GUESS in line or bool(SENSITIVE.match(line))


def store_the_yes(options: argparse.Namespace) -> str:
    """Tie the yes to the version that was shown, and open the next step."""
    said = Yes(options.message, options.source)
    path = plan_file(options.folder)
    closed = close(read_idea(path))
    try:
        # A run that was cut off here has already stored this yes.
        check(options.folder, STEP, said.message)
    except ApprovalError:
        # This refuses a file that changed after it was shown.
        record(options.folder, STEP, said)
    write_idea(path, closed)
    # Only the heading differs now, so the same yes covers it.
    ask(options.folder, STEP)
    record(options.folder, STEP, said)
    return "The interview is done. Every answer in IDEA.md is agreed."


# What the last words about sensitive data mean for an app that's about to go live.
GO_ON = {
    "had": "They've had the advice.",
    "not needed": "This kind needs no professional.",
    "declined": "They chose to go on without advice. Say the risk once, and go on.",
}


def ask_for_advice(options: argparse.Namespace) -> str:
    """Say whether real people's data may go in.

    Raises:
        NotAgreedError: The interview isn't done, or its answers wait for a yes.
        IdeaError: It has to wait for the advice.
    """
    idea = read_idea(plan_file(options.folder))
    if WAITS.search(idea):
        raise NotAgreedError(STILL_WAITS)
    if not ANSWERS.search(idea):
        raise NotAgreedError(NOT_DONE)
    found = SENSITIVE.search(idea)
    if not found:
        return "The interview found no sensitive data."
    if found["advice"] not in GO_ON:
        raise IdeaError(f"{NO_ADVICE}\n\n{found['words']}")
    return f"{GO_ON[found['advice']]}\n\n{found['words']}"


def use_a_document(options: argparse.Namespace) -> str:
    """Show a document line by line, or prove where its answers come from."""
    document = read_document(
        options.name or options.file.name, options.file.read_bytes()
    )
    if not options.found:
        return show(document)
    return describe(document, check_found(document, read_json(options.found)))


def use_a_transcript(options: argparse.Namespace) -> str:
    """Tidy what they said, and leave the transcript as it is."""
    return write_out(
        listen(options.file.read_bytes().decode("utf-8-sig", errors="replace"))
    )


COMMANDS = {
    "idea": add_words,
    "question": handle_a_question,
    "playback": play_answers_back,
    "yes": store_the_yes,
    "advice": ask_for_advice,
    "document": use_a_document,
    "voice": use_a_transcript,
}


def main(argv: list[str] | None = None) -> int:
    """Run one command, or say why it stopped."""
    options = build_parser().parse_args(argv)
    try:
        print(COMMANDS[options.command](options))
    except NotAgreedError as error:
        print(error, file=sys.stderr)
        return NOT_AGREED
    except (
        IdeaError,
        AnswersError,
        ApprovalError,
        DocumentError,
        SourceError,
        VoiceError,
        OSError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
