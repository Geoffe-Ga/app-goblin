"""What a check found, what it saw was fine, and what it couldn't settle."""

from dataclasses import dataclass, field

from goblin.rescue.files import Place

# Enough to look something up. A key used in forty files doesn't need forty.
SHOWN = 3


@dataclass(frozen=True)
class Leak:
    """One thing that's exposed, in words that hold no value from the app."""

    # What a later step looks up to say what closing it could break.
    kind: str
    what: str
    where: str


@dataclass
class Result:
    """Everything that one check has to say."""

    leaks: list[Leak] = field(default_factory=list)
    fine: list[str] = field(default_factory=list)
    unsure: list[str] = field(default_factory=list)


def name_places(places: list[Place]) -> str:
    """Name the first few places, and count the rest."""
    different = list(dict.fromkeys(map(str, places)))
    left = len(different) - SHOWN
    more = [f"and {left} more"] if left > 0 else []
    return "; ".join([*different[:SHOWN], *more])
