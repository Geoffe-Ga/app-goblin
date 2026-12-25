"""Keep how much a person wants explained while they build an app.

It's their setting, and never a guess about what they know.
"""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from goblin.teaching.record import change_record, damaged, read_record

DEPTH = "depth"


class Depth(Enum):
    """How much a stop explains."""

    TEACH = "teach"
    BRIEF = "brief"
    BUILD = "build"


@dataclass(frozen=True)
class Form:
    """What a stop looks like at one depth. An empty idea means there's none."""

    asked_with: str
    stop: str
    idea: str


FORMS = {
    Depth.TEACH: Form(
        "Teach me",
        "Give each recommendation in its four parts.",
        "Explain it in two or three sentences of your own, with their app in them.",
    ),
    Depth.BRIEF: Form(
        "Brief me",
        "Give each recommendation in its four parts, with one short sentence in each.",
        "Explain it in one sentence of your own, with their app in it.",
    ),
    Depth.BUILD: Form(
        "Just build",
        "Write this stop as one line and a question. The line holds your pick, the "
        "reason and the best case against it. Don't ask which way they lean.",
        "",
    ),
}
WARNINGS = "Give every warning in full, above the question."


def read_depth(app: Path) -> Depth | None:
    """Return the depth they chose, or None if they haven't chosen one.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: It can't be read.
    """
    held = read_record(app).get(DEPTH)
    try:
        return None if held is None else Depth(held)
    except ValueError as error:
        raise damaged() from error


def set_depth(app: Path, depth: Depth) -> None:
    """Keep the depth they chose, from the next stop on.

    Raises:
        RecordError: The app has no planning folder, or the record is damaged.
        OSError: It can't be read or written.
    """
    read_depth(app)
    change_record(app, DEPTH, depth.value)


def describe(depth: Depth) -> str:
    """Say how to write a stop at this depth."""
    form = FORMS[depth]
    return f"{form.asked_with}: {form.stop} {WARNINGS}"
