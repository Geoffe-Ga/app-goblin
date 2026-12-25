"""Read the sizes that a chat without code wrote down in SCOPE.md.

The page is a numbered list with a size for each feature, and the person's notes
under it. The words after the first heading are for people, because the spec has
them all.
"""

import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from goblin.decide.sheet import ID
from goblin.scope.choices import Choice, Scope
from goblin.spec.data import Feature, Spec, SpecError
from goblin.spec.page import page_path
from goblin.spec.stops import STOPS

NOT_CHOSEN = " (nobody chose it)"
SIZED = re.compile(
    rf"\d+\. \*\*(?P<name>.+)\*\* \(`(?P<id>{ID})`\): (?P<size>{'|'.join(STOPS)})"
    rf"(?P<open>{re.escape(NOT_CHOSEN)})?"
)
NUMBERED = re.compile(r"\d+\. \*\*")
NOTE, SETTLED = "- Notes: ", "- Settled: "
NEXT_PART = "## "
HOW_TO_WRITE = "no size can be read. Write it like 1. **Name** (`id`): Lean"


def scope_page(app: Path) -> Path:
    """Return where an app keeps the page with the sizes."""
    return page_path(app).with_name("SCOPE.md")


def has_sizes_by_hand(app: Path) -> bool:
    """Say whether SCOPE.md is still as a chat without code wrote it."""
    page = scope_page(app)
    if not page.is_file():
        return False
    # The script writes a table there, and never this list.
    lines = _lines(page.read_text(encoding="utf-8", errors="replace"))
    return any(NUMBERED.match(line) for _, line in lines)


def read_sizes(app: Path, spec: Spec) -> Scope:
    """Return the size of each feature.

    Raises:
        SpecError: One is missing, there twice or not in the spec.
        OSError: The page can't be read.
    """
    page = scope_page(app)
    known = {feature.id: feature for feature in spec.features}
    try:
        found = _read_list(page.read_text(encoding="utf-8"), known)
    except SpecError as error:
        raise SpecError(f"{page}, {error}") from error
    if missing := [each.name for each in spec.features if each.id not in found]:
        raise SpecError(f"{page} has no size for {', '.join(missing)}. Ask them.")
    return Scope(spec, tuple(found[each.id] for each in spec.features))


def _read_list(text: str, known: dict[str, Feature]) -> dict[str, Choice]:
    """Return the size and the notes for each feature in the list, by its ID."""
    found: dict[str, Choice] = {}
    latest = ""
    for number, line in _lines(text):
        if NUMBERED.match(line):
            choice = _read_size(number, line, known)
            latest = choice.feature.id
            if latest in found:
                raise SpecError(f"line {number}: {choice.feature.name} is there twice.")
            found[latest] = choice
        elif latest:
            found[latest] = _add_words(found[latest], line)
    return found


def _read_size(number: int, line: str, known: dict[str, Feature]) -> Choice:
    """Return the size in one line of the list.

    Raises:
        SpecError: It names no size, or no feature of the spec.
    """
    sized = SIZED.fullmatch(line)
    if sized is None:
        raise SpecError(f"line {number}: {HOW_TO_WRITE}")
    feature = known.get(sized["id"])
    if feature is None or feature.name != sized["name"]:
        raise SpecError(
            f"line {number}: spec.json has no {sized['name']} ({sized['id']})."
        )
    return Choice(feature, sized["size"], is_chosen=sized["open"] is None)


def _lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield each line of the list with its number, up to the next part."""
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith(NEXT_PART):
            return
        yield number, line.strip()


def _add_words(choice: Choice, line: str) -> Choice:
    """Add a note, or what was done about it, to the size above it."""
    if line.startswith(NOTE):
        return replace(choice, note=line.removeprefix(NOTE))
    if line.startswith(SETTLED):
        return replace(choice, settled=line.removeprefix(SETTLED))
    return choice
