"""Keep the interview's answers in IDEA.md, each with an ID that never moves.

Decisions and spec lines point to these IDs. So a corrected answer keeps its ID,
and a dropped one keeps its place, where no other answer can take it.

The heading says how far the interview is. The step finder looks for the one
that ANSWERED holds, and only a yes puts it there.
"""

import re
from collections.abc import Iterable
from typing import Any, NamedTuple

from goblin.interview.sources import Source, mark, read_sources
from goblin.state.look import ANSWERS, WAITING, WAITS

ANSWERED = "## Interview answers"
TOPICS = (
    "Who it's for",
    "What it must do first",
    "What it must never do",
    "What it remembers",
    "Where it runs",
    "What done looks like",
)
GUESS = " *(App Goblin's guess)*"
# Later steps read this topic, and its last words say how far the advice is.
SENSITIVE = "Sensitive data"
ADVICE = ("had", "not yet", "not needed", "declined")
DROPPED = "Dropped."

NOT_A_LIST = "The answers have to be a list."
FIELDS = "Give each answer a topic, a text and a guess, and nothing else."
NO_SOURCE = "Say where the answer came from, in sources, or mark it as a guess."
GUESSED = "A guess has no sources. If they said it, it isn't a guess."
NOT_WORDS = "A topic and its text have to be words."
NAME = "Give each topic a name, with no * or colon in it."
HOW_FAR = f"Say how far the advice on {SENSITIVE} is: {', '.join(ADVICE)}."
NONE_WAIT = "No answers wait for a yes. Play them back first."
SOMEONE_ELSES = (
    "IDEA.md already has interview answers that App Goblin didn't write. "
    "Ask the person about them, and give them another heading if they stay."
)

OURS = re.compile(
    rf"^(?:{re.escape(WAITING)}|{re.escape(ANSWERED)})\r?\n", re.MULTILINE
)
AGREED = re.compile(rf"^{re.escape(ANSWERED)}(?=\r?$)", re.MULTILINE)
NEXT_PART = re.compile(r"^#{1,2} ", re.MULTILINE)
LINE = re.compile(r"- \*\*A([1-9]\d*)\. ([^*:]+):\*\* .+")


class AnswersError(Exception):
    """The answers can't be kept as they are. Nothing was changed."""


class Answer(NamedTuple):
    """What was settled about one topic, and whether the goblin guessed it."""

    topic: str
    text: str
    guess: bool
    sources: tuple[Source, ...] = ()


def read_answers(given: Any) -> list[Answer]:
    """Check the answers that Claude wrote down for the play-back.

    Raises:
        AnswersError: One is damaged or said twice, or a topic is missing.
        SourceError: It's damaged where it says what the answer rests on.
    """
    if not isinstance(given, list):
        raise AnswersError(NOT_A_LIST)
    answers = [_read_answer(entry) for entry in given]
    topics = [answer.topic for answer in answers]
    if twice := sorted({topic for topic in topics if topics.count(topic) > 1}):
        raise AnswersError(f"{twice[0]} is there twice.")
    if missing := [topic for topic in TOPICS if topic not in topics]:
        raise AnswersError(
            f"Nothing about: {'; '.join(missing)}. Put in your guess, and mark it."
        )
    return answers


def play_back(idea: str, answers: Iterable[Answer]) -> tuple[str, str]:
    """Put the answers at the end of the idea, waiting for a yes.

    Returns:
        The whole idea file, and the lines to show the person.

    Raises:
        AnswersError: Someone else's words are where the answers go.
    """
    rest, known = _take_out(idea)
    lines = _lines(known, answers)
    gap = "\n" * (2 - min(2, len(rest) - len(rest.rstrip("\n"))))
    return f"{rest}{gap}{WAITING}\n\n{lines}", lines


def close(idea: str) -> str:
    """Mark the answers as agreed.

    Raises:
        AnswersError: No answers are waiting for a yes.
    """
    closed, found = WAITS.subn(ANSWERED, idea)
    if not found:
        raise AnswersError(NONE_WAIT)
    return closed


def reopen(idea: str) -> str:
    """Mark agreed answers as waiting again, because the idea is about to change."""
    return AGREED.sub(WAITING, idea)


def _read_answer(given: Any) -> Answer:
    """Read one answer, as one line that can't end its part of the file."""
    entry = _read_fields(given)
    topic, text = (" ".join(entry[field].split()) for field in ("topic", "text"))
    if not topic or set(topic) & set("*:"):
        raise AnswersError(NAME)
    if not text:
        raise AnswersError(f"{topic} needs an answer. Put in your guess, and mark it.")
    if not isinstance(entry["guess"], bool):
        raise AnswersError(f"Say whether {topic} is a guess: true or false.")
    if topic == SENSITIVE:
        text = f"{text} Advice: {entry['advice']}."
    if entry["guess"] == ("sources" in entry):
        raise AnswersError(f"{topic}: {GUESSED if entry['guess'] else NO_SOURCE}")
    if entry["guess"]:
        return Answer(topic, text, guess=True)
    return Answer(topic, text, guess=False, sources=read_sources(entry["sources"]))


def _read_fields(given: Any) -> dict[str, Any]:
    """Check that an answer has its fields, and nothing a reader would miss."""
    if not isinstance(given, dict):
        raise AnswersError(FIELDS)
    sensitive = str(given.get("topic")).split() == SENSITIVE.split()
    if sensitive and given.get("advice") not in ADVICE:
        raise AnswersError(HOW_FAR)
    wanted = {"topic", "text", "guess", *(["advice"] if sensitive else [])}
    if given.keys() - {"sources"} != wanted:
        raise AnswersError(FIELDS)
    if not isinstance(given["topic"], str) or not isinstance(given["text"], str):
        raise AnswersError(NOT_WORDS)
    return given


def _take_out(idea: str) -> tuple[str, dict[str, int]]:
    """Return the idea without its answers, and the ID each topic already has."""
    before, part, after = _split(idea)
    rest = before + after
    if OURS.search(rest) or ANSWERS.search(rest):
        raise AnswersError(SOMEONE_ELSES)
    return rest, _read_ids(part)


def _split(idea: str) -> tuple[str, str, str]:
    """Split the idea into what's before the answers, the answers, and the rest."""
    ours = OURS.search(idea)
    if not ours:
        return idea, "", ""
    following = NEXT_PART.search(idea, ours.end())
    end = following.start() if following else len(idea)
    return idea[: ours.start()], idea[ours.end() : end], idea[end:]


def _read_ids(part: str) -> dict[str, int]:
    """Read the ID of each topic, and stop at a line that isn't an answer."""
    ids = {}
    for line in filter(None, map(str.rstrip, part.split("\n"))):
        found = LINE.fullmatch(line)
        if not found:
            raise AnswersError(SOMEONE_ELSES)
        ids[found[2]] = int(found[1])
    return ids


def _lines(known: dict[str, int], answers: Iterable[Answer]) -> str:
    """Write a line for each answer, in the order of the IDs."""
    ids = known.copy()
    # A topic that isn't mentioned any more keeps its line, so its ID stays taken.
    said = dict.fromkeys(known, DROPPED)
    for topic, text, guess, sources in answers:
        ids.setdefault(topic, max(ids.values(), default=0) + 1)
        said[topic] = text + (GUESS if guess else mark(sources))
    return "".join(
        f"- **A{ids[topic]}. {topic}:** {said[topic]}\n"
        for topic in sorted(ids, key=ids.__getitem__)
    )
