"""Read the block of answers that a person pastes back from a decision sheet.

The block has a list for people and the same answers as data. The data counts.
Whatever else the person wrote in the block is handed back, so it isn't lost.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any

from goblin.decide.sheet import ID, LATER, OTHER, Decision, DecisionsError, Sheet

START = re.compile(rf"<!--\s*decide-answers sheet=({ID})\s*-->")
HEADING = "# Decisions: "
IN_THE_LIST = re.compile(rf"\d+\. \*\*.*\*\* \(`({ID})`\): (.*)")
NOTE_IN_THE_LIST = "- Notes: "
FENCE, FENCE_END = "```json", "```"
NO_PICK = "no answer"


class DamagedBlockError(DecisionsError):
    """The block isn't whole. The message names the line."""

    def __init__(self, line: int, problem: str) -> None:
        """Say which line is wrong, counted from 1, and what's wrong with it."""
        super().__init__(f"Line {line}: {problem}")


@dataclass(frozen=True)
class Answer:
    """What a person chose for one decision, and what they wrote beside it.

    The page calls it "deferred" when they pressed "Ask me later". The goblin's
    pick is in for_now then, and the choice isn't settled.
    """

    id: str
    status: str = "open"
    choice: tuple[str, ...] = ()
    other: str = ""
    notes: str = ""
    for_now: tuple[str, ...] = ()

    @property
    def is_settled(self) -> bool:
        """Say whether the person made this choice."""
        return self.status == "decided"


@dataclass(frozen=True)
class Answers:
    """Everything in a pasted block.

    A note is unsure when the list and the data held different words. Both are
    kept in it. The rest is each line that's no part of an answer, by number.
    """

    answers: tuple[Answer, ...]
    unsure_notes: tuple[str, ...] = ()
    rest: tuple[tuple[int, str], ...] = ()


@dataclass(frozen=True)
class _Listed:
    """One decision as the list shows it, and where."""

    line: int
    picks: str
    note: str | None = None


@dataclass(frozen=True)
class _Data:
    """The data in a block, and the line it starts on."""

    first: int
    text: str

    def line_of(self, words: str) -> int:
        """Return the line of these words, or the first line without them."""
        before, found, _ = self.text.partition(words)
        return self.first + before.count("\n") if found else self.first


def find_sheet_id(text: str) -> str:
    """Return the ID of the sheet that a pasted block answers."""
    return _start_of(_lines_of(text))[1]


def read_block(text: str, sheet: Sheet) -> Answers:
    """Return the answers in a pasted block.

    Raises:
        DamagedBlockError: Part of it is missing, changed or doesn't fit.
    """
    lines = _lines_of(text)
    start = _start_of(lines)[0]
    opening, closing = _find_fence(lines, start)
    data = _Data(opening + 1, "\n".join(lines[opening : closing - 1]))
    listed, extra = _read_list(lines[start : opening - 1], start + 1)
    answers = []
    unsure = []
    for answer in _read_data(data, closing, sheet):
        seen = listed.get(answer.id)
        decision = next(each for each in sheet.decisions if each.id == answer.id)
        if seen and seen.picks != describe(answer, decision):
            raise DamagedBlockError(
                seen.line,
                f'the list says "{seen.picks}", and the data further down says '
                f'"{describe(answer, decision)}". Ask which one they mean.',
            )
        kept = _keep_both(answer, seen)
        if kept != answer:
            unsure.append(answer.id)
        answers.append(kept)
    extra += enumerate(lines[: start - 1], 1)
    extra += enumerate(lines[closing:], closing + 1)
    rest = [(line, words) for line, words in extra if words]
    return Answers(tuple(answers), tuple(unsure), tuple(sorted(rest)))


def describe(answer: Answer, decision: Decision) -> str:
    """Return the choice in words, the way the page's list writes it."""
    labels = decision.options | {
        LATER: f"Ask me later ({name_the_pick(answer, decision)} for now)",
        OTHER: f"Other: {answer.other or '(blank)'}",
    }
    return (
        "; ".join(labels.get(each, each).strip() for each in answer.choice) or NO_PICK
    )


def name_the_pick(answer: Answer, decision: Decision) -> str:
    """Return what the goblin goes with until the person decides."""
    return " and ".join(decision.options.get(each, each) for each in answer.for_now)


def _lines_of(text: str) -> list[str]:
    """Split a block into lines, without the spaces that a paste can add."""
    return [line.strip() for line in text.split("\n")]


def _start_of(lines: list[str]) -> tuple[int, str]:
    """Return the line where the block starts, and the ID of its sheet."""
    starts = [
        (number, found[1])
        for number, line in enumerate(lines, 1)
        if (found := START.fullmatch(line))
    ]
    if not starts:
        raise DamagedBlockError(
            1, "this isn't a block of answers. One starts with <!-- decide-answers."
        )
    if len(starts) > 1:
        raise DamagedBlockError(
            starts[1][0], "a second block starts here. Save one block at a time."
        )
    return starts[0]


def _find_fence(lines: list[str], start: int) -> tuple[int, int]:
    """Return the lines that open and close the data."""
    opening = _find(FENCE, lines, start, "the block ends before its data starts")
    return opening, _find(FENCE_END, lines, opening, "the block ends inside its data")


def _find(words: str, lines: list[str], after: int, problem: str) -> int:
    """Return the first line with just these words, or say the block is cut off."""
    try:
        return lines.index(words, after) + 1
    except ValueError as error:
        raise DamagedBlockError(
            len(lines), f"{problem}. Ask them to copy it again."
        ) from error


def _read_list(
    lines: list[str], first: int
) -> tuple[dict[str, _Listed], list[tuple[int, str]]]:
    """Return what the list says for each decision, and the lines it can't have."""
    listed: dict[str, _Listed] = {}
    extra = []
    latest = None
    for number, line in enumerate(lines, first):
        found = IN_THE_LIST.fullmatch(line)
        if found and found[1] not in listed:
            latest = found[1]
            listed[latest] = _Listed(number, found[2].strip())
        elif latest and line.startswith(NOTE_IN_THE_LIST) and not listed[latest].note:
            seen = listed[latest]
            note = line.removeprefix(NOTE_IN_THE_LIST).strip()
            listed[latest] = _Listed(seen.line, seen.picks, note)
        elif not line.startswith(HEADING):
            extra.append((number, line))
    return listed, extra


def _read_data(data: _Data, end: int, sheet: Sheet) -> Iterator[Answer]:
    """Check the data against the sheet, and yield its answers in the sheet's order."""
    known = {decision.id: decision for decision in sheet.decisions}
    found: dict[str, Answer] = {}
    for each in _load_answers(data, sheet.id):
        answer = _read_entry(each, data)
        line = data.line_of(f'"id": "{answer.id}"')
        if answer.id not in known:
            raise DamagedBlockError(line, f"the sheet doesn't ask about {answer.id}.")
        if answer.id in found:
            raise DamagedBlockError(line, f"{answer.id} is answered twice.")
        if problem := _find_problem(answer, known[answer.id]):
            raise DamagedBlockError(line, f"{known[answer.id].title}: {problem}")
        found[answer.id] = answer
    if missing := [each.title for each in sheet.decisions if each.id not in found]:
        raise DamagedBlockError(end, f"nothing is said about {', '.join(missing)}.")
    yield from (found[each.id] for each in sheet.decisions)


def _load_answers(data: _Data, sheet_id: str) -> list[Any]:
    """Return the entries in the data, if it's for this sheet."""
    try:
        held = json.loads(data.text)
    except json.JSONDecodeError as error:
        raise DamagedBlockError(
            data.first + error.lineno - 1, f"the data is broken here: {error.msg}."
        ) from error
    if not isinstance(held, dict) or held.get("sheet") != sheet_id:
        raise DamagedBlockError(
            data.line_of('"sheet"'), f"the data isn't for the sheet {sheet_id}."
        )
    answers = held.get("answers")
    if not isinstance(answers, list):
        raise DamagedBlockError(data.first, "the data has no list of answers.")
    return answers


def _read_entry(held: Any, data: _Data) -> Answer:
    """Turn one entry of the data into an answer, or name its line."""
    try:
        return read_answer(held)
    except (KeyError, TypeError) as error:
        problem = "part of this answer is missing or isn't made of words."
        raise DamagedBlockError(
            data.line_of(f'"id": "{_id_in(held)}"'), problem
        ) from error


def read_answer(held: Any) -> Answer:
    """Return an answer from the data that a page writes.

    Raises:
        KeyError: A part is missing.
        TypeError: It isn't made of words.
    """
    words = [held[each] for each in ("id", "status", "other", "notes")]
    lists = [held["choice"], held.get("for_now", [])]
    if not all(isinstance(each, list) for each in lists):
        raise TypeError(lists)
    if not all(isinstance(each, str) for each in (*words, *lists[0], *lists[1])):
        raise TypeError(words)
    return Answer(
        id=held["id"],
        status=held["status"],
        choice=tuple(held["choice"]),
        other=held["other"],
        notes=held["notes"],
        for_now=tuple(lists[1]),
    )


def _id_in(held: Any) -> object:
    """Return the ID in an entry, if it has one."""
    return held.get("id") if isinstance(held, dict) else None


def _find_problem(answer: Answer, decision: Decision) -> str | None:
    """Say what a page couldn't have written, if there's anything."""
    unknown = [
        *sorted({*answer.choice} - {*decision.options, LATER, OTHER}),
        *sorted({*answer.for_now} - {*decision.options}),
    ]
    alone = not decision.multi or LATER in answer.choice
    if unknown:
        return f"{unknown[0]} isn't one of its options."
    if alone and len(answer.choice) > 1:
        return "it has more than one choice."
    if (LATER in answer.choice) != bool(answer.for_now):
        return "the pick for now doesn't fit the choice."
    if answer.status != _status_of(answer):
        return f'"{answer.status}" doesn\'t fit the choice.'
    return None


def _status_of(answer: Answer) -> str:
    """Return the status that the page gives to a choice."""
    if LATER in answer.choice:
        return "deferred"
    real = [each for each in answer.choice if each != OTHER or answer.other]
    return "decided" if real else "open"


def _keep_both(answer: Answer, seen: _Listed | None) -> Answer:
    """Add the list's note to the data's when a person changed one of them."""
    in_data = re.sub(r"\n+", " / ", answer.notes)
    if seen is None or not seen.note or seen.note == in_data.strip():
        return answer
    notes = "\n\n".join(filter(None, (answer.notes, seen.note)))
    return replace(answer, notes=notes)
