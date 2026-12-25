"""What a check found, what it saw was fine, and what it couldn't settle."""

from dataclasses import dataclass, field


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
