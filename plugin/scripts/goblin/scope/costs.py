"""Say what an app costs each month once it's online, and which size adds to that.

The prices come from references/costs.md, where each one has a source and a day. Two
features that run on the same thing share it, so it's counted once.
"""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from goblin.scope.choices import Choice
from goblin.spec.data import SpecError
from goblin.spec.uses import HOSTING, USES

# The line in costs.md that a forecast goes by.
ADDS = "Adds each month"
RANGE = re.compile(r"\$(?P<low>\d+) to \$(?P<high>\d+)\. (?P<why>.+)")
NO_SERVER = (
    "At these sizes the app needs no server of its own, so nothing is paid to keep it "
    "online."
)
NOT_IN_IT = (
    "The monthly cost leaves out your Claude plan, and anything else the app may buy, "
    "like text messages."
)


@dataclass(frozen=True)
class Price:
    """What one thing adds to the bill each month, in dollars."""

    name: str
    low: int
    high: int
    why: str
    # The page it was read at, with the day.
    source: str

    def say(self) -> str:
        """Write the range."""
        return f"${self.low} to ${self.high} a month"

    def explain(self) -> str:
        """Say what the range depends on, and where it was read."""
        return f"{self.why} Read at {self.source}."


# The price of the app itself, and of everything in USES.
Prices = Mapping[str, Price]


def read_price(name: str, line: str, source: str) -> Price:
    """Read a price from its line in costs.md.

    Raises:
        SpecError: The line doesn't start with a range.
    """
    found = RANGE.fullmatch(line)
    if not found:
        raise SpecError(
            f'"{name}" in costs.md needs "{ADDS}", with a range like "$0 to $5." and '
            "the reason."
        )
    low, high = int(found["low"]), int(found["high"])
    return Price(name, low, high, found["why"], source)


def uses(choice: Choice) -> set[str]:
    """Return what a size runs on, with what the smaller ones in it run on."""
    return {each for size in choice.kept for each in size.uses}


def say_extra(choice: Choice, prices: Prices) -> str:
    """Say what a size adds to the bill, or nothing when it adds nothing."""
    return ", ".join(
        f"adds {prices[each].say()} ({prices[each].name.lower()})"
        for each in (HOSTING, *USES)
        if each in uses(choice)
    )


def write_costs(
    choices: Sequence[Choice], prices: Prices, *, has_server: bool = True
) -> Iterator[str]:
    """Yield what the whole app costs each month, and then why.

    An app without a server of its own pays for hosting only at a size that needs it.
    """
    parts: dict[str, list[str]] = {HOSTING: []} if has_server else {}
    parts |= _find_needed(choices)
    if not parts:
        yield f"{NO_SERVER} {NOT_IN_IT}"
        return
    low = sum(prices[each].low for each in parts)
    high = sum(prices[each].high for each in parts)
    yield f"Once it's online, about **${low} to ${high} a month**. {NOT_IN_IT}"
    for each, features in parts.items():
        price = prices[each]
        whose = f", for {' and '.join(features)}" if features else ""
        yield f"- {price.name}: {price.say()}{whose}. {price.explain()}"


def _find_needed(choices: Sequence[Choice]) -> dict[str, list[str]]:
    """Return what these sizes run on, with the names of the features that need it."""
    needed_by = {
        each: [choice.feature.name for choice in choices if each in uses(choice)]
        for each in (HOSTING, *USES)
    }
    return {each: by for each, by in needed_by.items() if by}
