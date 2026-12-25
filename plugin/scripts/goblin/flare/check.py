"""Check that a fresh thread could work from a draft, and name everything it lacks.

The person said one sentence. The rest comes from reading the code, so each line of
code in the draft has to be in the app the way it's written there.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from goblin.epic.data import LONGEST_TITLE, check_risk
from goblin.flare.place import find_place
from goblin.gate.change import ChangedFile
from goblin.gate.risk import find_risks
from goblin.spec.words import check_lines, check_parts, part_of

BUG, FEATURE = "bug", "feature"
PRIORITIES = ("P0", "P1", "P2", "P3")
# More than this can't be read in one sitting, so it's built in steps.
MOST_LINES = 300
FEWEST_PARTS, MOST_PARTS = 2, 5
# Every issue has these. A split report has them once for each part.
PIECE_WORDS = ("title", "goal")
PIECE_LISTS = ("code", "done", "lines")
# What the person has to read before they say "now". A split report has it by part.
RISKS = "risks"
REPORT_LISTS = ("kind", "priority", "hole", "unsure", "related", "parts")
BUG_WORDS = ("expected", "actual")
BUG_LISTS = {
    "repeat": 'A bug needs "repeat", the steps that show it.',
    "code": 'A bug needs "code", with the line where it goes wrong first.',
}


def find_problems(held: Any, app: Path) -> Iterator[str]:
    """Say everything that's wrong with a draft."""
    parts = part_of(held, "parts", [])
    is_bug = part_of(held, "kind") == BUG
    more = [*(("repeat",) if is_bug else ()), *(() if parts else (RISKS,))]
    yield from check_parts(
        held,
        "The draft",
        words=("said", *PIECE_WORDS, *(BUG_WORDS if is_bug else ())),
        others=(*PIECE_LISTS, *REPORT_LISTS, *more),
    )
    yield from _check_choices(held)
    for part in ("repeat", "unsure"):
        yield from check_lines(part_of(held, part, []), part, "The draft")
    if is_bug:
        yield from (each for part, each in BUG_LISTS.items() if not part_of(held, part))
    if not _are_numbers(part_of(held, "related", [])):
        yield 'The draft needs "related" to be a list of issue numbers.'
    yield from _check_piece(held, "The draft", app, is_split=bool(parts))
    if parts:
        yield from _check_split(parts, app)


def _check_choices(held: Any) -> Iterator[str]:
    """Say which choice is missing, or isn't one of those there are."""
    for part, choices in (("kind", (BUG, FEATURE)), ("priority", PRIORITIES)):
        if part_of(held, part) not in choices:
            yield f'The draft needs "{part}", one of {", ".join(choices)}.'
    if not isinstance(part_of(held, "hole"), bool):
        yield (
            'The draft needs "hole", true or false: could someone use this to get in, '
            "to see other people's data or to run up a bill? When in doubt, it's true."
        )


def _check_split(parts: Any, app: Path) -> Iterator[str]:
    """Say what's wrong with the parts of a report that's too big for one issue."""
    if not isinstance(parts, list) or not FEWEST_PARTS <= len(parts) <= MOST_PARTS:
        yield (
            f'"parts" has to be a list of {FEWEST_PARTS} to {MOST_PARTS}, in the order '
            "they get built. Something bigger is a new feature for the plan."
        )
        return
    for number, part in enumerate(parts, 1):
        where = f"Part {number}"
        yield from check_parts(
            part, where, words=PIECE_WORDS, others=(*PIECE_LISTS, RISKS)
        )
        yield from _check_piece(part, where, app, is_split=False)


def _check_piece(held: Any, where: str, app: Path, *, is_split: bool) -> Iterator[str]:
    """Say what's wrong with something that becomes an issue of its own."""
    if len(str(part_of(held, "title"))) > LONGEST_TITLE:
        yield f"{where} needs a title of {LONGEST_TITLE} characters at most."
    done = part_of(held, "done", [])
    yield from check_lines(done, "done", where)
    if not done and not is_split:
        yield f'{where} needs "done", what somebody can check when it\'s finished.'
    if not is_split:
        yield from _check_size(part_of(held, "lines"), where)
    problems = [*_check_code(part_of(held, "code", []), where, app)]
    yield from problems
    if not is_split and not problems:
        yield from _check_risks(held, where)


def _check_size(lines: Any, where: str) -> Iterator[str]:
    """Say whether something is too big to read in one sitting."""
    # To Python, true is a number.
    if not isinstance(lines, int) or lines is True or lines < 1:
        yield f'{where} needs "lines", about how many lines of code will change.'
    elif lines > MOST_LINES:
        yield (
            f'{where} is too big for one pull request. Split it into "parts" of '
            f"{MOST_LINES} lines at most, each of them useful by itself."
        )


def _check_code(code: Any, where: str, app: Path) -> Iterator[str]:
    """Say which line of code isn't in the app."""
    if not isinstance(code, list):
        yield f'{where} needs "code" to be a list.'
        return
    for number, each in enumerate(code, 1):
        spot = f"{where}, code {number}"
        problems = [*check_parts(each, spot, words=("file", "code"), others=("line",))]
        yield from problems
        if not problems and find_place(app, each) is None:
            yield (
                f"{spot} isn't in the app. Copy one whole line from the file as it is "
                "now, and name the file from the top of the repo."
            )


def _check_risks(held: Any, where: str) -> Iterator[str]:
    """Say which risky change the person wouldn't hear about before their yes.

    The merge gate goes by the words in the code. Where it would stop this work, the
    person has to know now, or they'd be asked twice.
    """
    risks = part_of(held, RISKS)
    if not isinstance(risks, list):
        yield f'{where} needs "{RISKS}", a list. With nothing risky in it, it\'s empty.'
        return
    problems = [
        problem
        for number, risk in enumerate(risks, 1)
        for problem in check_risk(risk, f"{where}, risk {number}")
    ]
    yield from problems
    if problems:
        return
    named = {kind for risk in risks for kind in risk["kinds"]}
    touched = [
        ChangedFile((each["file"],), f"+{each['code']}", is_clear=True)
        for each in part_of(held, "code", [])
    ]
    for kind, file in dict(find_risks(touched)).items():
        if kind not in named:
            yield (
                f'{where} touches {kind} in {file}, and "{RISKS}" doesn\'t say so. Add '
                "what changes there, the worst that could happen and how to undo it."
            )


def _are_numbers(held: Any) -> bool:
    """Say whether this is a list of issue numbers."""
    return isinstance(held, list) and all(
        isinstance(each, int) and each is not True and each > 0 for each in held
    )
