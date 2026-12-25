"""What a size runs on that costs money every month, in the spec's data."""

from collections.abc import Iterator
from typing import Any

# The app itself, which every size needs. No spec has to name it.
HOSTING = "railway"
# What a size may name. Each has its price in references/costs.md, under this name.
USES = ("database",)


def check_uses(held: Any, spot: str) -> Iterator[str]:
    """Say what's wrong with the list of what a size runs on."""
    if not isinstance(held, list) or not all(each in USES for each in held):
        yield f'{spot} needs "uses" to be a list with any of these: {", ".join(USES)}.'
