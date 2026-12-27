"""Write the forecast for every size of an app's features, to read in the chat."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from goblin.scope.choices import Choice, read_scope, scope_path
from goblin.scope.costs import Prices, say_extra, write_costs
from goblin.scope.forecast import Pace, say_time, say_too_few
from goblin.scope.pages import cell
from goblin.scope.words import count
from goblin.spec.data import Spec
from goblin.spec.stops import STOPS

CHOSEN, PICKED = "The sizes they chose", "App Goblin's picks"
NO_EXTRA = "nothing extra"


@dataclass(frozen=True)
class Basis:
    """What a forecast goes by. Without a pace there's no time in it.

    Without prices there's no money in it, and the reason says why.
    """

    pace: Pace | None
    epics: int
    prices: Prices | None
    no_prices: str = ""


def write_forecast(app: Path, spec: Spec, basis: Basis) -> str:
    """Return the time and the money for the plan, and for each size.

    Raises:
        SpecError: The sizes they chose don't fit the spec.
        OSError: They can't be read.
    """
    has_chosen = scope_path(app).exists()
    chosen = (
        read_scope(app, spec).choices
        if has_chosen
        else tuple(Choice(each, each.pick) for each in spec.features)
    )
    pieces = sum(choice.to_build for choice in chosen)
    pace, prices = basis.pace, basis.prices
    time = (
        f"To build, **{say_time(pace, pieces)}**. {pace.say_basis()}"
        if pace
        else say_too_few(basis.epics)
    )
    costs = write_costs(chosen, prices or {}, has_server=spec.has_server)
    money = "\n".join(costs) if prices else basis.no_prices
    whose = CHOSEN if has_chosen else PICKED
    parts = [f"{whose}, about {count(pieces)}.", time, money]
    if pace or prices:
        parts.append("\n".join(_write_rows(spec, basis)))
    return "\n\n".join(parts)


def _write_rows(spec: Spec, basis: Basis) -> Iterator[str]:
    """Yield a line for each feature, with a forecast for each of its sizes."""
    yield f"| Feature | {' | '.join(STOPS)} |"
    yield "|---" * (len(STOPS) + 1) + "|"
    for feature in spec.features:
        cells = (_say(Choice(feature, stop), basis) for stop in STOPS)
        yield f"| {cell(feature.name)} | {' | '.join(cells)} |"


def _say(choice: Choice, basis: Basis) -> str:
    """Say what one size takes to build, and what it adds to the bill."""
    parts = (
        say_time(basis.pace, choice.to_build) if basis.pace else "",
        say_extra(choice, basis.prices) if basis.prices else "",
    )
    return ", ".join(filter(None, parts)) or NO_EXTRA
