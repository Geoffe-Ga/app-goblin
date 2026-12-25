"""Keep what was looked up for a spec apart from what nobody knows yet.

A fact counts as known only with where it was read and on which day. Without
both it's listed as unknown, whoever is sure of it.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any

from goblin.spec.words import check_parts, one_line, part_of


@dataclass(frozen=True)
class Fact:
    """A question the spec rests on, and the answer if one was found."""

    question: str
    answer: str
    source: str
    read: str

    @property
    def is_known(self) -> bool:
        """Say whether someone can check the answer where it was read."""
        return bool(self.answer and self.source and self.read)


def build_fact(held: dict[str, str]) -> Fact:
    """Turn data that was checked into a fact."""
    return Fact(
        question=one_line(held["question"]),
        answer=one_line(held.get("answer", "")),
        source=one_line(held.get("source", "")),
        read=held.get("read", ""),
    )


def check_facts(facts: Any) -> Iterator[str]:
    """Say what's wrong with the list of facts."""
    if not isinstance(facts, list):
        yield 'The spec needs "facts", a list of what was looked up. It may be empty.'
        return
    for number, fact in enumerate(facts, 1):
        where = f"Fact {number}"
        yield from check_parts(
            fact, where, words=("question",), may=("answer", "source", "read")
        )
        read = part_of(fact, "read")
        if read is not None and not _is_day(read):
            yield f'{where} needs "read" to be a day, like 2026-12-24.'


def _is_day(read: object) -> bool:
    """Say whether this is a day, written the one way that sorts."""
    try:
        return date.fromisoformat(str(read)).isoformat() == read
    except ValueError:
        return False
