"""Say how far the questions are, from what the app's folder already holds.

Each question is kept until its answer is in IDEA.md, and each answer is saved
before the next question goes out. So an interview that was broken off carries on
from the files, and not from memory.
"""

import re
from pathlib import Path

from goblin.state.look import ANSWERS, WAITS

# More than this, and people give up before they've seen what comes of it.
MOST_QUESTIONS = 15
RECAP_EVERY = 5
# The one that waits for an answer, beside IDEA.md.
PENDING = "QUESTION.md"

# A quoted line starts with a mark, so nobody's words can pass for this one.
ASKED = re.compile(r"^\*\*App Goblin asked:\*\*\r?$", re.MULTILINE)

NO_MORE = "Ask nothing more, and play the answers back."
ALL_ANSWERED = (
    "The questions are done: the answers are in IDEA.md. Ask none of them again."
)
RECAP = "First send a short recap, and ask whether they'd like to go on."
KEPT = "Question {} is kept until it has an answer. Send it now, and wait."
STILL_WAITS = (
    "Question {} went out and has no answer yet. It's in {}. Send it again, and save "
    "the answer with --asked and that file:"
)


def count_answered(idea: str) -> int:
    """Count the questions that were saved with an answer."""
    return len(ASKED.findall(idea))


def say_what_comes_next(idea: str) -> str:
    """Name the number of the next question, or say that there's none."""
    if WAITS.search(idea) or ANSWERS.search(idea):
        return ALL_ANSWERED
    answered = count_answered(idea)
    left = MOST_QUESTIONS - answered
    if left <= 0:
        return f"Answered so far: {answered}. {NO_MORE}"
    most = "it's the last one" if left == 1 else f"{left} is the most you can still ask"
    said = f"Answered so far: {answered}. Next is question {answered + 1}, and {most}."
    return f"{said} {RECAP}" if answered and answered % RECAP_EVERY == 0 else said


def keep_question(beside: Path, idea: str, question: bytes) -> str:
    """Keep a question until it's answered, in place of the one before it."""
    beside.with_name(PENDING).write_bytes(question)
    return KEPT.format(count_answered(idea) + 1)


def drop_question(beside: Path) -> None:
    """Forget the question that waits, because it's settled."""
    beside.with_name(PENDING).unlink(missing_ok=True)


def find_question(beside: Path, idea: str) -> str:
    """Return the question that still waits, or say what comes next."""
    waiting = beside.with_name(PENDING)
    if not waiting.is_file():
        return say_what_comes_next(idea)
    question = waiting.read_text(encoding="utf-8", errors="replace").strip()
    return f"{STILL_WAITS.format(count_answered(idea) + 1, waiting)}\n\n{question}"
