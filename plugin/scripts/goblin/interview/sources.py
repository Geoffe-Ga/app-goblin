"""Keep where each answer came from, and ask when two sources disagree.

An answer that isn't a guess quotes the words it rests on, and those words have to
be in IDEA.md. So no answer can be made up and passed off as theirs, and nobody
has to pick between a document and the person.
"""

import re
from collections.abc import Iterable, Iterator
from enum import Enum
from itertools import combinations
from typing import Any, NamedTuple

from goblin.interview.progress import ASKED
from goblin.interview.voice import TEENS
from goblin.interview.voice import TENS as FROM_THIRTY
from goblin.safety.quote import tidy_source


class Kind(Enum):
    """What brought the words in."""

    CHAT = "chat"
    VOICE = "voice"
    DOCUMENT = "document"
    PICTURE = "picture"


NAMED = (Kind.DOCUMENT, Kind.PICTURE)
SPOKEN = "In their words, said out loud"
WRITTEN = "In their words"
FROM_A_QUESTION = re.compile(r"(chat|voice), question ([1-9]\d*)")
ONE_LETTER = re.compile(r"[A-Za-z][.)]?")
FROM_A_FILE = re.compile(r"\*\*From a (?:document|picture), (.+):\*\*")
QUOTED = "> "

FIELDS = (
    'Give each source "from", like chat or plan.pdf, and "said", the words it rests '
    'on. "holds" is false for one that the person said no to.'
)
NEEDS_A_NAME = "Give the document or picture a --name, as the person calls it."
NAME_THE_QUESTION = (
    'A letter alone proves nothing. Say which question it answers, like "chat, '
    'question 4".'
)
NONE_HOLDS = "At least one source has to hold."
BAD_NAME = 'A name can\'t hold a *, and it can\'t be "chat" or "voice".'

UP_TO_TWELVE = (
    *("two", "three", "four", "five", "six", "seven"),
    *("eight", "nine", "ten", "eleven", "twelve"),
)
SMALL = {
    "dozen": 12,
    **{word: value for value, word in enumerate((*UP_TO_TWELVE, *TEENS), start=2)},
}
TENS = {
    word: 10 * place for place, word in enumerate(("twenty", *FROM_THIRTY), start=2)
}
WORDS = SMALL | TENS
TIMES = {"hundred": 100, "thousand": 1_000, "million": 1_000_000}
# A comma belongs to a number when three digits follow it. In "10,20" it doesn't.
NUMBER_WORD = re.compile(r"\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?|[a-z]+")
CUT = "..."


class SourceError(Exception):
    """An answer doesn't rest on what was said. Nothing was changed."""


class Source(NamedTuple):
    """Where an answer was read or heard, and the words themselves."""

    place: str
    said: str
    holds: bool = True


class Said(NamedTuple):
    """A line of the idea, its source, and the number of the question it answers."""

    name: str
    text: str
    question: int = 0


def title(kind: Kind, name: str | None) -> str:
    """Return the line that goes above the words in IDEA.md.

    Raises:
        SourceError: A document or picture has no name, or one that can't be used.
    """
    if kind not in NAMED:
        return SPOKEN if kind is Kind.VOICE else WRITTEN
    if not name or not name.strip():
        raise SourceError(NEEDS_A_NAME)
    label = tidy_source(name)
    if "*" in label or label.lower() in {Kind.CHAT.value, Kind.VOICE.value}:
        raise SourceError(BAD_NAME)
    return f"From a {kind.value}, {label}"


def read_sources(given: Any) -> tuple[Source, ...]:
    """Read the sources of one answer.

    Raises:
        SourceError: One is damaged, there are none, or none of them holds.
    """
    if not isinstance(given, list) or not given:
        raise SourceError(FIELDS)
    sources = tuple(map(_read_source, given))
    if not any(source.holds for source in sources):
        raise SourceError(NONE_HOLDS)
    return sources


def check_said(idea: str, answers: Iterable[tuple[str, tuple[Source, ...]]]) -> None:
    """Check that every quote is in the idea file, where its source says.

    Raises:
        SourceError: The words aren't there.
    """
    parts = list(_read_parts(idea))
    for topic, sources in answers:
        for source in sources:
            held = [part.text for part in parts if _is_from(source, part)]
            if not _holds(held, source.said):
                raise SourceError(
                    f'{topic}: IDEA.md has no "{source.said}" from {source.place}. '
                    "Copy the words as they are in there, add the ones that are "
                    "missing, or mark the answer as a guess."
                )


def _holds(held: list[str], said: str) -> bool:
    """Say whether the words are there. A letter has to be what a line starts with."""
    if ONE_LETTER.fullmatch(said):
        letter = said[0].lower()
        return any(_picks(line.strip().lower(), letter) for line in held)
    return _plain(said) in _plain(" ".join(held))


def _picks(line: str, letter: str) -> bool:
    """Say whether a line chooses this option, as "b" and "b, because" do.

    "A page" and "I want" start with a word, and not with a letter someone chose.
    """
    ends = r"(?:$|[.,:;)!-])" if letter in "ai" else r"\b"
    return bool(re.match(letter + ends, line))


def ask_about_clashes(answers: Iterable[tuple[str, tuple[Source, ...]]]) -> None:
    """Stop when two sources give different numbers for the same thing.

    Raises:
        SourceError: They do. It holds one question for each topic.
    """
    questions = [
        f"- {topic}: {' and '.join(_tell(source) for source in clash)}. Which holds?"
        for topic, sources in answers
        if (clash := _find_clash(sources))
    ]
    if questions:
        raise SourceError(
            "These numbers differ:\n"
            + "\n".join(questions)
            + "\n\nIf they're about different things, quote only the words that settle "
            "the topic, and run this again. If they're about the same thing, ask the "
            "person, and don't pick one yourself. Save what they say, add it as a "
            'source, and give the other one "holds": false.'
        )


def mark(sources: tuple[Source, ...]) -> str:
    """Say after an answer where it came from, and what they said no to."""
    hold = " and ".join(_places(sources, holds=True))
    others = " and ".join(_places(sources, holds=False))
    against = f"; {others} said something else" if others else ""
    return f" *(from {hold}{against})*"


def numbers_in(said: str) -> frozenset[float]:
    """Return every number in a text, written in digits or in words.

    "One" counts only at the end of a number, as in "twenty one". On its own it's
    rarely a number: "one of us", "that one".
    """
    count = _Count()
    for word in NUMBER_WORD.findall(said.lower()):
        count.hear(word)
    return frozenset(count.found)


class _Count:
    """The numbers heard so far, and whether the next word can belong to the last."""

    def __init__(self) -> None:
        """Start with none."""
        self.found: list[float] = []
        self.follows = False
        self.adds = False

    def hear(self, word: str) -> None:
        """Take in the next word."""
        if word in TIMES:
            last = self.found.pop() if self.follows else 1
            self._keep(_times(last, TIMES[word]))
        elif word[0].isdigit():
            self._keep(float(word.replace(",", "")), adds=False)
        elif word in WORDS or (word == "one" and self._carries_on(1)):
            self._add(WORDS.get(word, 1))
        # "A hundred and fifty" is one number, and "ten and twenty" are two.
        elif not (word == "and" and self.adds and self.found[-1] >= TIMES["hundred"]):
            self.follows = self.adds = False

    def _keep(self, number: float, *, adds: bool = True) -> None:
        self.found.append(number)
        self.follows, self.adds = True, adds

    def _add(self, value: float) -> None:
        """Put a word on the end of the number before it, or start a new one."""
        before = self.found.pop() if self._carries_on(value) else 0
        self._keep(before + value)

    def _carries_on(self, value: float) -> bool:
        """Say whether a word this small belongs to the number before it."""
        return self.adds and _adds(self.found[-1], value)


def _read_source(given: Any) -> Source:
    """Read one source, with its words on one line."""
    if not isinstance(given, dict) or not {"from", "said"} <= given.keys():
        raise SourceError(FIELDS)
    if given.keys() - {"from", "said", "holds"}:
        raise SourceError(FIELDS)
    words = (given["from"], given["said"])
    holds = given.get("holds", True)
    if not isinstance(holds, bool) or not all(
        isinstance(each, str) and each.strip() for each in words
    ):
        raise SourceError(FIELDS)
    place, said = (" ".join(each.split()) for each in words)
    _check_place(place, said)
    return Source(place, said, holds)


def _check_place(place: str, said: str) -> None:
    """Check that the place has a usable name, and tells enough about the words."""
    if "*" in place:
        raise SourceError(BAD_NAME)
    if ONE_LETTER.fullmatch(said) and not FROM_A_QUESTION.fullmatch(place):
        raise SourceError(NAME_THE_QUESTION)


def _read_parts(idea: str) -> Iterator[Said]:
    """Return each quoted line of the idea with the source it stands under."""
    name, asked, answers = None, 0, False
    for line in idea.splitlines():
        if line.startswith(QUOTED):
            if name:
                yield Said(name, line.removeprefix(QUOTED), asked if answers else 0)
        elif line.startswith("## "):
            name, answers = None, False
        elif ASKED.fullmatch(line):
            name, asked, answers = None, asked + 1, True
        elif line.strip():
            name = _name_of(line.strip())


def _name_of(line: str) -> str | None:
    """Return the source that a line above a quote names, or None."""
    if named := FROM_A_FILE.fullmatch(line):
        return named[1]
    if line == f"**{SPOKEN}:**":
        return Kind.VOICE.value
    return Kind.CHAT.value if line == f"**{WRITTEN}:**" else None


def _is_from(source: Source, part: Said) -> bool:
    """Say whether a place is in this source, as "plan.pdf, line 5" is."""
    name = part.name
    if answered := FROM_A_QUESTION.fullmatch(source.place):
        return (answered[1], int(answered[2])) == (name, part.question)
    start = name.removesuffix(CUT)
    if start and start != name:
        # The idea file holds the start of a long name.
        return source.place.startswith(start)
    return source.place == name or source.place.startswith(f"{name}, ")


def _plain(text: str) -> str:
    """Leave out what can differ between two copies of the same words."""
    return " ".join(text.replace("\u2019", "'").lower().split())


def _find_clash(sources: tuple[Source, ...]) -> tuple[Source, Source] | None:
    """Return two sources that hold and give different numbers.

    Two numbers from the same place aren't compared, because "15 minutes" and
    "2 rooms" can both be right. The skill has Claude look out for the rest.
    """
    hold = [source for source in sources if source.holds]
    for one, other in combinations(hold, 2):
        first, second = numbers_in(one.said), numbers_in(other.said)
        differ = not (first <= second or second <= first)
        if differ and _name_place(one) != _name_place(other):
            return one, other
    return None


def _tell(source: Source) -> str:
    """Write what one source says."""
    return f'{source.place} says "{source.said}"'


def _name_place(source: Source) -> str:
    """Name a source as the person knows it. To them, every question was the chat."""
    asked = FROM_A_QUESTION.fullmatch(source.place)
    return asked[1] if asked else source.place


def _places(sources: tuple[Source, ...], *, holds: bool) -> list[str]:
    """Name each place once."""
    return list(
        dict.fromkeys(
            _name_place(source) for source in sources if source.holds is holds
        )
    )


def _times(before: float, times: float) -> float:
    """Multiply the end of a number, so "two thousand five hundred" stays right."""
    end = before % (times * 10)
    return before - end + end * times


def _adds(before: float, value: float) -> bool:
    """Say whether a word carries on the number before it, as in "twenty five"."""
    if before >= TIMES["hundred"] and before % TIMES["hundred"] == 0:
        return value < TIMES["hundred"]
    return before % TIMES["hundred"] in TENS.values() and value < min(TENS.values()) / 2
