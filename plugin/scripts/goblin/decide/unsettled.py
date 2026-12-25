"""Stop work that depends on a choice the person hasn't made yet.

An issue names the decisions it depends on, in a line like
"Needs decisions: database, payments", or "Needs decisions: none".
"""

import re
from dataclasses import dataclass, replace
from pathlib import Path

from goblin.decide.block import Answer, Answers, describe, name_the_pick
from goblin.decide.defaults import load_defaults
from goblin.decide.record import load_answers, save
from goblin.decide.sheet import (
    ID,
    OTHER,
    Decision,
    DecisionsError,
    Sheet,
    list_sheets,
    sheet_path,
)

NEEDS = re.compile(r"^\W*needs decisions?\W*:(.*)$", re.IGNORECASE | re.MULTILINE)
NAME = re.compile(rf"(?:{ID}/)?{ID}")
NONE = "none"


@dataclass(frozen=True)
class Asked:
    """One decision, the sheet that asks it and the answer so far.

    changed says which of the goblin's own choices it rests on and has changed.
    """

    sheet: Sheet
    decision: Decision
    answer: Answer
    changed: str = ""

    @property
    def name(self) -> str:
        """Return the name that only this decision has."""
        return f"{self.sheet.id}/{self.decision.id}"

    @property
    def is_settled(self) -> bool:
        """Say whether they made this choice, and it still rests on the same things."""
        return self.answer.is_settled and not self.changed

    def is_called(self, name: str) -> bool:
        """Say whether this name means it, with or without its sheet."""
        return name in {self.decision.id, self.name}


def list_decisions(app: Path) -> list[Asked]:
    """Return every decision on every sheet of an app.

    Raises:
        DecisionsError: A sheet or its answers can't be read.
    """
    changed = {
        name: f"{default.title} was {was} then, and is {default.choice} now"
        for default in load_defaults(app)
        for name, was in default.ask_again.items()
    }
    return [
        Asked(sheet, decision, answer, changed.get(f"{sheet.id}/{decision.id}", ""))
        for sheet in list_sheets(app)
        for decision, answer in zip(
            sheet.decisions, load_answers(app, sheet), strict=True
        )
    ]


def check_issue(app: Path, issue: str) -> str:
    """Return why work on an issue can start.

    Raises:
        DecisionsError: It can't, and this says what to ask first.
    """
    asked = list_decisions(app)
    named = _read_names(issue, asked, {each.id for each in load_defaults(app)})
    unsettled = [each for each in asked if not each.is_settled]
    if not unsettled:
        return "It can start. Every decision is settled."
    if not named:
        raise DecisionsError(_say_name_them(unsettled))
    in_the_way = [each for each in unsettled if any(map(each.is_called, named))]
    if in_the_way:
        raise DecisionsError(_say_ask_first(in_the_way))
    return "\n".join(
        (
            "It can start. By its own words it doesn't depend on these, which "
            "aren't settled:",
            *map(describe_unsettled, unsettled),
        )
    )


def _read_names(issue: str, asked: list[Asked], defaults: set[str]) -> set[str]:
    """Return the decisions an issue names, or "none" if it says so.

    It can name one of the goblin's own choices too. Those are always settled.
    """
    lines = NEEDS.findall(issue)
    named = {name for line in lines for name in NAME.findall(line.lower())}
    known = {NONE, *defaults}
    if lost := sorted(name for name in named - known if not _find(asked, name)):
        raise DecisionsError(f"No sheet asks about {', '.join(lost)}.")
    return named


def _say_name_them(unsettled: list[Asked]) -> str:
    """Say that an issue has to name what it depends on."""
    return "\n".join(
        (
            "The issue doesn't say which decisions it depends on, and these aren't "
            "settled:",
            *map(describe_unsettled, unsettled),
            f'Add a line to the issue, like "Needs decisions: '
            f'{unsettled[0].decision.id}" or "Needs decisions: {NONE}", and run '
            "this again.",
        )
    )


def _say_ask_first(in_the_way: list[Asked]) -> str:
    """Say what the person has to choose before the work starts."""
    return "\n".join(
        (
            "Ask the person before you start. This work depends on a choice they "
            "haven't made:",
            *map(describe_unsettled, in_the_way),
            "Show them the case for each option, from the sheet. Then save what "
            "they say in chat with decisions.py settle.",
        )
    )


def describe_unsettled(each: Asked) -> str:
    """Say what isn't settled, what holds for now and where the options are."""
    pick = name_the_pick(each.answer, each.decision)
    now = f"going with {pick} for now" if pick else "they gave no answer"
    if each.changed:
        chosen = describe(each.answer, each.decision)
        now = f"they chose {chosen}, but {each.changed}"
    options = "; ".join(
        f"{label} ({option})" for option, label in each.decision.options.items()
    )
    return (
        f"- {each.decision.title} ({each.name}): {now}. "
        f"Settle it before {each.decision.needed_for}. Options: {options}. "
        f"Sheet: {sheet_path(Path(), each.sheet.id).as_posix()}"
    )


def settle(app: Path, name: str, choice: list[str], other: str, note: str) -> Asked:
    """Record what the person chose in chat, and return the settled decision.

    Raises:
        DecisionsError: The name or the choice doesn't fit one decision.
        OSError: A file can't be read or written.
    """
    asked = find_one(list_decisions(app), name)
    sheet, decision, before = asked.sheet, asked.decision, asked.answer
    answer = Answer(
        id=decision.id,
        status="decided",
        choice=_check_choice(decision, choice, other),
        other=other or before.other,
        notes="\n\n".join(filter(None, (before.notes, note))),
    )
    answers = [
        answer if each.id == answer.id else each for each in load_answers(app, sheet)
    ]
    save(app, sheet, Answers(tuple(answers)), asked=frozenset({decision.id}))
    return replace(asked, answer=answer, changed="")


def find_one(asked: list[Asked], name: str) -> Asked:
    """Return the only decision that a name can mean.

    Raises:
        DecisionsError: There's none, or more than one.
    """
    found = _find(asked, name)
    if not found:
        raise DecisionsError(f"No sheet asks about {name}.")
    if len(found) > 1:
        raise DecisionsError(f"Say which one: {', '.join(e.name for e in found)}.")
    return found[0]


def _check_choice(decision: Decision, choice: list[str], other: str) -> tuple[str, ...]:
    """Return a choice that the sheet can hold."""
    picked = (*choice, OTHER) if other else tuple(choice)
    if not picked or not {*choice} <= {*decision.options}:
        options = ", ".join(decision.options)
        raise DecisionsError(f"Choose from {options}, or use --other.")
    if len(picked) > 1 and not decision.multi:
        raise DecisionsError(f"{decision.title} takes one choice.")
    return picked


def _find(asked: list[Asked], name: str) -> list[Asked]:
    """Return the decisions that a name can mean."""
    return [each for each in asked if each.is_called(name)]
