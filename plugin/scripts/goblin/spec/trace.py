"""Prove that everything the person settled has a feature that carries it out.

An answer has an ID in IDEA.md, like A3. A decision goes by its ID on the sheet,
with the sheet's in front when two sheets ask about the same thing.
"""

import re
from pathlib import Path

from goblin.decide.sheet import DecisionsError
from goblin.decide.unsettled import Asked, find_one, list_decisions
from goblin.interview.answers import DROPPED, LINE, NEXT_PART, OURS
from goblin.spec.data import Spec, SpecError, spec_path

# A dropped topic only keeps its place in the list.
NO_LONGER = f": {DROPPED}"
NO_SUCH_ANSWER = "IDEA.md has no such answer, or it was dropped."
ANSWER_ID = re.compile(r"A[1-9]\d*")


def trace(app: Path, spec: Spec) -> str:
    """Say how much of what was settled has a place in the spec.

    Raises:
        SpecError: An answer or a decision has none, or a feature points nowhere.
        DecisionsError: A decision sheet can't be read.
        OSError: The idea can't be read.
    """
    answers, decisions = read_answers(app), list_decisions(app)
    settled = answers | {
        each.name: f"{each.name}. {each.decision.title}" for each in decisions
    }
    placed: set[str] = set()
    problems = []
    for feature in spec.features:
        for name in feature.carries_out:
            try:
                placed.add(_find(name, answers, decisions))
            except DecisionsError as error:
                problems.append(f"{feature.name} points to {name}. {error}")
    problems += [
        f"No feature carries out {words}"
        for name, words in settled.items()
        if name not in placed
    ]
    if problems:
        lines = "\n".join(f"- {problem}" for problem in problems)
        raise SpecError(
            f'Fix this in {spec_path(app)} first, in "carries_out":\n{lines}'
        )
    return (
        f"Every answer ({len(answers)}) and decision ({len(decisions)}) has a feature "
        "that carries it out."
    )


def read_answers(app: Path) -> dict[str, str]:
    """Return the interview's answers by ID, without the dropped ones.

    Raises:
        SpecError: There are none with an ID.
        OSError: The idea can't be read.
    """
    path = spec_path(app).with_name("IDEA.md")
    idea = path.read_text(encoding="utf-8") if path.is_file() else ""
    found: dict[str, str] = {}
    if start := OURS.search(idea):
        following = NEXT_PART.search(idea, start.end())
        part = idea[start.end() : following.start() if following else len(idea)]
        for line in LINE.finditer(part):
            words = line[0].removeprefix("- ").replace("**", "")
            found[f"A{line[1]}"] = words
    if not found:
        raise SpecError(
            f"{path} has no interview answers with an ID, so nobody can tell whether "
            "the spec has them all. Play them back with the interview skill first."
        )
    return {
        name: words for name, words in found.items() if not words.endswith(NO_LONGER)
    }


def _find(name: str, answers: dict[str, str], decisions: list[Asked]) -> str:
    """Return the full name of what a feature points to.

    Raises:
        DecisionsError: There's no such thing, or more than one.
    """
    if not ANSWER_ID.fullmatch(name):
        return find_one(decisions, name).name
    if name not in answers:
        raise DecisionsError(NO_SUCH_ANSWER)
    return name
