"""Write the forecast for every size of an app's features, to read in the chat."""

from collections.abc import Iterator
from pathlib import Path

from goblin.scope.choices import Choice, read_scope, scope_path
from goblin.scope.forecast import Pace, say_time, say_too_few
from goblin.scope.pages import cell
from goblin.scope.words import count
from goblin.spec.data import Spec
from goblin.spec.stops import STOPS

CHOSEN, PICKED = "The sizes they chose", "App Goblin's picks"


def write_forecast(app: Path, spec: Spec, pace: Pace | None, found: int) -> str:
    """Return a table with a time for each size, and what it rests on.

    Args:
        app: The app's repo or folder, which may hold the sizes they chose.
        spec: Its spec, with every size.
        pace: What the finished epics say, or None when there are too few of them.
        found: How many finished epics there are.

    Raises:
        SpecError: The sizes they chose don't fit the spec.
        OSError: They can't be read.
    """
    if pace is None:
        return say_too_few(found)
    has_chosen = scope_path(app).exists()
    chosen = (
        read_scope(app, spec).choices
        if has_chosen
        else tuple(Choice(each, each.pick) for each in spec.features)
    )
    pieces = sum(choice.to_build for choice in chosen)
    whose = CHOSEN if has_chosen else PICKED
    total = f"{whose}, about {count(pieces)}: **{say_time(pace, pieces)}**."
    return "\n\n".join([total, "\n".join(_write_rows(spec, pace)), pace.say_basis()])


def _write_rows(spec: Spec, pace: Pace) -> Iterator[str]:
    """Yield a line for each feature, with a time for each of its sizes."""
    yield f"| Feature | {' | '.join(STOPS)} |"
    yield "|---" * (len(STOPS) + 1) + "|"
    for feature in spec.features:
        times = (say_time(pace, Choice(feature, stop).to_build) for stop in STOPS)
        yield f"| {cell(feature.name)} | {' | '.join(times)} |"
