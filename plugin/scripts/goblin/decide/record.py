"""Keep a sheet's answers as data, and as a part of DECISIONS.md for people.

Each sheet has one part of the file. The words around it are never touched.
"""

import json
from dataclasses import asdict
from pathlib import Path

from goblin.decide.block import Answer, Answers, describe, name_the_pick, read_answer
from goblin.decide.defaults import forget_asking, load_defaults, write_files
from goblin.decide.page import (
    decisions_path,
    put_part,
    read_page,
    write_data,
    write_together,
)
from goblin.decide.sheet import (
    Decision,
    DecisionsError,
    Sheet,
    answers_path,
    path_in_app,
)
from goblin.state.look import PLANNING_FOLDER


def save(
    app: Path,
    sheet: Sheet,
    answers: Answers,
    asked: frozenset[str] = frozenset(),
    page: str | None = None,
) -> list[str]:
    """Save the answers, and return what changed since the last time.

    asked holds the ID of each decision the person was just asked about. Those
    and the ones that changed no longer have to be asked again. page is the text to
    start from, in place of the file that's there.

    Raises:
        DecisionsError: Someone changed this sheet's part of the file by hand.
        OSError: A file can't be read or written.
    """
    changes = _find_changes(app, sheet, answers)
    held = {"sheet": sheet.id, "answers": [_as_data(each) for each in answers.answers]}
    before = read_page(app) if page is None else page
    page = put_part(before, f"sheet {sheet.id}", write_part(sheet, answers))
    files = {answers_path(app, sheet.id): write_data(held), decisions_path(app): page}
    defaults = load_defaults(app)
    fresh = {f"{sheet.id}/{each}" for each in {*asked, *changes}}
    if (settled := forget_asking(defaults, fresh)) != defaults:
        files |= write_files(app, page, settled)
    write_together(files)
    return [*changes.values()]


def write_part(sheet: Sheet, answers: Answers) -> str:
    """Write one sheet's answers for people to read."""
    source = path_in_app(sheet.id).relative_to(PLANNING_FOLDER)
    parts = [
        f"## {sheet.title}",
        f"The options and the case for each are in [the sheet]({source}).",
    ]
    for answer, decision in zip(answers.answers, sheet.decisions, strict=True):
        parts += [f"### {decision.title}", _write_choice(answer, decision)]
        if answer.notes:
            lines = answer.notes.split("\n")
            parts.append("\n".join(f"> {line}".rstrip() for line in lines))
    return "\n\n".join(parts)


def _write_choice(answer: Answer, decision: Decision) -> str:
    """Write what was chosen, and say it when that isn't settled."""
    if answer.is_settled:
        return f"**{describe(answer, decision)}** (`{decision.id}`)"
    pick = name_the_pick(answer, decision)
    now = f"{pick} for now" if pick else describe(answer, decision)
    return (
        f"**Not settled: {now}** (`{decision.id}`)\n\n"
        f"Ask again before {decision.needed_for}."
    )


def load_answers(app: Path, sheet: Sheet) -> list[Answer]:
    """Return the saved answer to each question. One with none is still open.

    Raises:
        DecisionsError: The file isn't as it was written.
    """
    saved = _read_saved(app, sheet)
    return [saved.get(each.id, Answer(each.id)) for each in sheet.decisions]


def _read_saved(app: Path, sheet: Sheet) -> dict[str, Answer]:
    """Return only the answers that were saved, by decision."""
    path = answers_path(app, sheet.id)
    if not path.exists():
        return {}
    try:
        return {
            each["id"]: read_answer(each)
            for each in json.loads(path.read_text(encoding="utf-8"))["answers"]
        }
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise DecisionsError(f"{path} can't be read: {error!r}") from error


def _as_data(answer: Answer) -> dict[str, object]:
    """Return an answer the way the page writes it."""
    held = asdict(answer)
    if not answer.for_now:
        del held["for_now"]
    return held


def _find_changes(app: Path, sheet: Sheet, answers: Answers) -> dict[str, str]:
    """Say what each decision was the last time, if it was something else."""
    saved = _read_saved(app, sheet)
    return {
        decision.id: f"{decision.title}: {_say_before(saved[decision.id], decision)}"
        for answer, decision in zip(answers.answers, sheet.decisions, strict=True)
        if saved.get(decision.id, answer) != answer
    }


def _say_before(answer: Answer, decision: Decision) -> str:
    """Say what an answer was, with its note."""
    note = f', with the note "{answer.notes}"' if answer.notes else ""
    return f"it was {describe(answer, decision)}{note}"
