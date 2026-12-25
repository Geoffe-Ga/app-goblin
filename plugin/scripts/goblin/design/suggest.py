"""Pick the starting point that fits what the person said in the interview.

Each starting point lists the words that point to it, and ENDING says how they
may end. An answer about what the app must do first counts three times, because
a salon that also sells shampoo is a booking app. The person sees two others
beside the pick, and chooses.
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from goblin.design.starters import STARTERS, kinds, read_starter
from goblin.interview.answers import AGREED, NEXT_PART

LINE = re.compile(r"- \*\*(A\d+)\. ([^*:]+):\*\* (.+)")
# "book" is there for books, booked and booking, but "list" isn't for listen, and
# "plan" isn't for plane.
ENDING = r"(?:s|e?d|ing|e?rs?|ors?|ions?)?"
WEIGHTS = {"What it must do first": 3, "Who it's for": 1, "What done looks like": 1}
# The one with the least character of its own, for when nothing points anywhere.
PLAINEST = "tool"
OTHERS = 2
NO_ANSWERS = (
    "IDEA.md has no answers that the person agreed to. Finish the interview first, "
    "or ask them which starting point fits."
)


class SuggestError(Exception):
    """Nothing can be suggested yet. The message says why."""


class Fit(NamedTuple):
    """How well a starting point fits, and the words and answers that say so."""

    kind: str
    score: int
    words: list[str]
    answers: list[str]


def suggest(idea: str, folder: Path = STARTERS) -> list[Fit]:
    """Return the best starting point, then two others to show beside it.

    Raises:
        SuggestError: The person hasn't agreed to the answers yet.
    """
    agreed = AGREED.search(idea)
    answers = LINE.findall(NEXT_PART.split(idea[agreed.end() :])[0]) if agreed else []
    if not answers:
        raise SuggestError(NO_ANSWERS)
    fits = [_measure(kind, answers, folder) for kind in kinds(folder)]
    fits.sort(key=lambda fit: (-fit.score, fit.kind != PLAINEST, fit.kind))
    return fits[: OTHERS + 1]


def describe_fits(fits: list[Fit], folder: Path = STARTERS) -> Iterator[str]:
    """Say which one to start with and why, and what else to show."""
    best, *others = fits
    held = read_starter(best.kind, folder)
    yield f"Start with: {best.kind}"
    yield f"It's for: {held['covers']}"
    yield f"It looks like: {held['look']}"
    if best.score:
        words = ", ".join(f'"{word}"' for word in best.words)
        yield f"Why: they said {words} ({', '.join(best.answers)})."
    else:
        yield "Why: nothing they said points to one, and this is the plainest."
    if best.score and others[0].score == best.score:
        yield f"{others[0].kind} fits as well. Ask what people open the app for first."
    yield "\nShow these two beside it:"
    for fit in others:
        held = read_starter(fit.kind, folder)
        yield f"- {fit.kind}: {held['covers']} {held['look']}"
    yield "\nBuild a page for each with the start command, and let the person choose."


def _measure(kind: str, answers: list[tuple[str, str, str]], folder: Path) -> Fit:
    """Count the words in the answers that point to one starting point."""
    known = "|".join(map(re.escape, read_starter(kind, folder)["fits"]))
    pattern = re.compile(rf"\b(?:{known}){ENDING}\b", re.IGNORECASE)
    score = 0
    words: list[str] = []
    names: list[str] = []
    for name, topic, text in answers:
        found = {word.lower() for word in pattern.findall(text)}
        if weight := WEIGHTS.get(topic) if found else None:
            score += weight * len(found)
            words += sorted(found - {*words})
            names.append(name)
    return Fit(kind, score, words, names)
