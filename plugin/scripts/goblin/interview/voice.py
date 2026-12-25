"""Tidy a spoken idea, and find what may have been heard wrong.

The transcript itself never changes. The tidy copy loses only sounds and stutters,
and a number that sounds like another one becomes a question in it. So nobody can
build on "fifty" when the person said "fifteen".
"""

import re
from collections.abc import Iterator
from typing import NamedTuple

TEENS = (
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
TENS = ("thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
# Speech software writes numbers both ways.
PAIRS = [
    *zip(TEENS, TENS, strict=True),
    *((str(teen), str((teen - 10) * 10)) for teen in range(13, 20)),
]
SOUNDS_LIKE = {word: pair for pair in PAIRS for word in pair}

OTHER_WORDS = (
    "two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty"
    "|hundreds?|thousands?|millions?|dozens?|half|twice"
)
NUMBER = re.compile(
    rf"(?<![\w$])\$?\d+(?:[.,:]\d+)*%?"
    rf"|\b(?:{'|'.join((*TEENS, *TENS))}|{OTHER_WORDS})\b",
    re.IGNORECASE,
)

# "Uh-huh" is a yes and "uh-uh" is a no, so a sound with a hyphen stays.
# "ER" is a hospital, and "mm" is a size.
SOUND = re.compile(
    r"(,?\s*)(?<![\w'-])(?:(?i:u+m+|u+h+|e+r+m+|h+m+)|[Ee]r)(?![\w'-]|\s+huh\b)[,.]*\s*"
)
# Only words that nobody says twice on purpose, as in "no no" or "very very".
STUTTER = re.compile(
    r"\b(a|an|and|but|for|i|in|it|my|of|on|or|the|to|we|with)(?:,?\s+\1\b)+",
    re.IGNORECASE,
)
NAME = re.compile(r"(?<=\s)[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)*")
AFTER_AN_END = re.compile(r"[.!?][\"')]*\s+$")
NOT_NAMES = frozenset(
    {
        *("I", "I'm", "I'd", "I'll", "I've", "OK", "Okay"),
        *("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"),
        *("Sunday", "January", "February", "March", "April", "May", "June"),
        *("July", "August", "September", "October", "November", "December"),
    }
)
AROUND = 4
NOTHING_SAID = "The transcript is empty. Ask them to say it again."


class Heard(NamedTuple):
    """A tidy copy of what someone said, and what to check with them."""

    tidy: str
    doubts: tuple[str, ...]
    numbers: tuple[str, ...]
    names: tuple[str, ...]


class VoiceError(Exception):
    """There's nothing to tidy."""


def listen(transcript: str) -> Heard:
    """Tidy a transcript, and collect everything that may have been misheard.

    Raises:
        VoiceError: Nobody said anything in it.
    """
    if not transcript.strip():
        raise VoiceError(NOTHING_SAID)
    said = _drop_noise(" ".join(transcript.replace("\u2019", "'").split()))
    found = [(match, _pair(match[0])) for match in NUMBER.finditer(said)]
    return Heard(
        tidy=_mark(said, found),
        doubts=tuple(_ask(said, match, pair) for match, pair in found if pair),
        numbers=_once(match[0] for match, pair in found if not pair),
        names=_once(_find_names(said)),
    )


def write_out(heard: Heard) -> str:
    """Write what to work from, and what to check before going on."""
    parts = [f"Tidied, to work from:\n\n{heard.tidy}"]
    checks = [
        *(f"- Ask, and don't guess: {doubt}" for doubt in heard.doubts),
        *_list("- Say these numbers back: ", heard.numbers),
        *_list("- Check how these names are spelled: ", heard.names),
    ]
    if checks:
        parts.append("Check with the person:\n\n" + "\n".join(checks))
    return "\n\n".join(parts)


def _drop_noise(said: str) -> str:
    """Take out sounds and stutters, and nothing that carries a meaning."""
    # A comma in front of the sound is a pause of theirs, so it stays.
    without = STUTTER.sub(r"\1", SOUND.sub(r"\1 ", said))
    tidy = re.sub(r"\s+([,.!?])", r"\1", " ".join(without.split()))
    return tidy[:1].upper() + tidy[1:]


def _pair(number: str) -> tuple[str, str] | None:
    """Return the two numbers it could be, or None if it sounds like no other."""
    amount = number.lower().lstrip("$").rstrip("%")
    # In "3:15" it's the minutes that get misheard.
    return SOUNDS_LIKE.get(amount.rpartition(":")[2])


def _mark(said: str, found: list[tuple[re.Match[str], tuple[str, str] | None]]) -> str:
    """Put a question where a number could be another one."""
    for match, pair in reversed(found):
        if pair:
            open_question = f"[{_either(match[0], pair)}?]"
            said = said[: match.start()] + open_question + said[match.end() :]
    return said


def _either(number: str, pair: tuple[str, str]) -> str:
    """Write both numbers the way this one was written, like "$15 or $50"."""
    # In "13:30" the hour sounds like another number too, and isn't in doubt.
    hour, colon, end = number.rpartition(":")
    low, high = pair
    current = low if low in end.lower() else high
    return " or ".join(
        hour + colon + re.sub(current, each, end, flags=re.IGNORECASE) for each in pair
    )


def _ask(said: str, match: re.Match[str], pair: tuple[str, str]) -> str:
    """Ask about a number, with the words around it so they know which one."""
    before = said[: match.start()].split()[-AROUND:]
    after = said[match.end() :].split()[:AROUND]
    around = " ".join([*before, "...", *after])
    either = _either(match[0], pair)
    return f'"{around}" {either[:1].upper()}{either[1:]}?'


def _find_names(said: str) -> Iterator[str]:
    """Find capitals in the middle of a sentence, which speech software gives names.

    One that starts a sentence can't be told from any other first word.
    """
    for match in NAME.finditer(said):
        name = match[0]
        if AFTER_AN_END.search(said[: match.start()]):
            name = name.partition(" ")[2]
        if name and name not in NOT_NAMES:
            yield name


def _once(words: Iterator[str]) -> tuple[str, ...]:
    """Keep the first of each, in the order they were said."""
    return tuple(dict.fromkeys(words))


def _list(opening: str, words: tuple[str, ...]) -> list[str]:
    """Write one line for a group of words, or none."""
    return [f"{opening}{', '.join(words)}"] if words else []
