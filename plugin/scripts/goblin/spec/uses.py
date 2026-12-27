"""What a size runs on that costs money every month, in the spec's data."""

from collections.abc import Iterator
from typing import Any

from goblin.spec.words import part_of

# The app itself. Every size needs it, and no spec has to name it, unless the spec says
# that the app has no server of its own.
HOSTING = "railway"
# What a size may name. Each has its price in references/costs.md, under this name.
USES = ("database",)


def add_hosting(uses: tuple[str, ...]) -> tuple[str, ...]:
    """Return what a size runs on in an app without a server of its own.

    Whatever it names is kept online, and the app's plan pays for that.
    """
    return tuple(dict.fromkeys((HOSTING, *uses))) if uses else ()


def check_uses(held: Any, spot: str) -> Iterator[str]:
    """Say what's wrong with the list of what a size runs on."""
    if not isinstance(held, list) or not all(each in (HOSTING, *USES) for each in held):
        yield (
            f'{spot} needs "uses" to be a list with any of these: '
            f"{', '.join((HOSTING, *USES))}."
        )


def check_server(held: Any, features: list[Any]) -> Iterator[str]:
    """Say what's wrong with the part about the app's own server."""
    if not isinstance(held, bool):
        yield 'The spec needs "own_server" to be true or false. Leave it out for true.'
    elif held and any(map(_names_hosting, features)):
        yield (
            f"A size uses {HOSTING}, and the app has a server at every size. Take it "
            'out, or say "own_server": false.'
        )


def _names_hosting(feature: Any) -> bool:
    """Say whether any size of a feature runs on hosting. What's no list has none."""
    sizes = part_of(feature, "sizes")
    lists = [part_of(size, "uses") for size in sizes] if isinstance(sizes, list) else []
    return any(isinstance(each, list) and HOSTING in each for each in lists)
