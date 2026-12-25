"""Keep a sheet's answers as data, and as a part of DECISIONS.md for people.

Each sheet has one part of the file, between two marks. The words outside the
marks are never touched. A part that someone changed by hand isn't replaced.
"""

import hashlib
import json
import re
from dataclasses import asdict
from pathlib import Path

from goblin.decide.block import Answer, Answers, describe, name_the_pick, read_answer
from goblin.decide.sheet import (
    Decision,
    DecisionsError,
    Sheet,
    answers_path,
    sheet_path,
)
from goblin.state.look import PLANNING_FOLDER

TITLE = "# Decisions\n"
OPENING = "<!-- answers to {}, written by decisions.py -->"
CLOSING = "<!-- end of {}, fingerprint {} -->"


def decisions_path(app: Path) -> Path:
    """Return where an app keeps its decisions."""
    return app / PLANNING_FOLDER / "DECISIONS.md"


def save(app: Path, sheet: Sheet, answers: Answers) -> list[str]:
    """Save the answers, and return what changed since the last time.

    Raises:
        DecisionsError: Someone changed this sheet's part of the file by hand.
        OSError: A file can't be read or written.
    """
    page = decisions_path(app)
    # Bytes, so the line endings in someone else's words stay as they are.
    before = page.read_bytes().decode("utf-8") if page.exists() else TITLE
    after = put_part(before, sheet.id, write_part(sheet, answers))
    changes = _find_changes(app, sheet, answers)
    held = {"sheet": sheet.id, "answers": [_as_data(each) for each in answers.answers]}
    _write_whole(page, after)
    _write_whole(
        answers_path(app, sheet.id),
        json.dumps(held, indent=2, ensure_ascii=False) + "\n",
    )
    return changes


def write_part(sheet: Sheet, answers: Answers) -> str:
    """Write one sheet's answers for people to read."""
    source = sheet_path(Path(), sheet.id).relative_to(PLANNING_FOLDER).as_posix()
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


def put_part(text: str, sheet_id: str, part: str) -> str:
    """Return the file with this part in it, in its old place if it had one.

    Raises:
        DecisionsError: The old part isn't as it was written.
    """
    opening = OPENING.format(sheet_id)
    fresh = f"{opening}\n\n{part}\n\n{CLOSING.format(sheet_id, _fingerprint(part))}"
    marks = CLOSING.format(re.escape(sheet_id), "([0-9a-f]+)")
    old = re.search(
        rf"^{re.escape(opening)}\r?\n(.*?)\r?\n{marks}\r?$",
        text,
        re.DOTALL | re.MULTILINE,
    )
    if old is None:
        if opening in text:
            raise DecisionsError(_by_hand(sheet_id))
        ends = text[len(text.rstrip()) :].count("\n")
        gap = "\n" * max(0, 2 - ends)
        return f"{text}{gap}{fresh}\n"
    if _fingerprint(old[1]) != old[2]:
        raise DecisionsError(_by_hand(sheet_id))
    return text[: old.start()] + fresh + text[old.end() :]


def _by_hand(sheet_id: str) -> str:
    """Say what to do about a part that someone changed."""
    return (
        f"The part of DECISIONS.md about {sheet_id} was changed by hand, so it wasn't "
        "replaced. Ask what that change should mean, move its words outside the "
        "part, delete the part with both of its marks and run this again."
    )


def _fingerprint(part: str) -> str:
    """Return a short name for these words that ignores how lines end."""
    plain = part.replace("\r\n", "\n").strip()
    return hashlib.sha256(plain.encode()).hexdigest()[:16]


def load_answers(app: Path, sheet: Sheet) -> list[Answer]:
    """Return the saved answer to each question. One with none is still open.

    Raises:
        DecisionsError: The file isn't as it was written.
    """
    path = answers_path(app, sheet.id)
    try:
        held = json.loads(path.read_text(encoding="utf-8"))["answers"]
        saved = {each["id"]: read_answer(each) for each in held}
    except FileNotFoundError:
        saved = {}
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise DecisionsError(f"{path} can't be read: {error!r}") from error
    return [saved.get(each.id, Answer(each.id)) for each in sheet.decisions]


def _as_data(answer: Answer) -> dict[str, object]:
    """Return an answer the way the page writes it."""
    held = asdict(answer)
    if not answer.for_now:
        del held["for_now"]
    return held


def _find_changes(app: Path, sheet: Sheet, answers: Answers) -> list[str]:
    """Name each decision that had another choice or note the last time."""
    return [
        f"{decision.title}: {_say_before(before, decision)}"
        for before, answer, decision in zip(
            load_answers(app, sheet), answers.answers, sheet.decisions, strict=True
        )
        if before not in {answer, Answer(answer.id)}
    ]


def _say_before(answer: Answer, decision: Decision) -> str:
    """Say what an answer was, with its note."""
    note = f', with the note "{answer.notes}"' if answer.notes else ""
    return f"it was {describe(answer, decision)}{note}"


def _write_whole(path: Path, text: str) -> None:
    """Write a file beside the old one before it takes its place.

    A full disk then can't leave half of it.
    """
    fresh = path.with_name(f".{path.name}.new")
    fresh.write_bytes(text.encode())
    fresh.replace(path)
