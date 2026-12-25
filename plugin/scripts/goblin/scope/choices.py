"""What a person chose on the scope slider, and the data it's kept in."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from goblin.spec.data import STOPS, Feature, Size, Spec, spec_path


@dataclass(frozen=True)
class Choice:
    """The size that one feature gets, and what the person wrote beside it."""

    feature: Feature
    stop: str
    note: str = ""

    @property
    def size(self) -> Size:
        """Return the chosen size."""
        return self.feature.sizes[STOPS.index(self.stop)]

    @property
    def kept(self) -> tuple[Size, ...]:
        """Return the chosen size and the smaller ones, which it holds."""
        return self.feature.sizes[: STOPS.index(self.stop) + 1]

    @property
    def cut(self) -> tuple[Size, ...]:
        """Return the bigger sizes."""
        return self.feature.sizes[STOPS.index(self.stop) + 1 :]


@dataclass(frozen=True)
class Scope:
    """A choice for every feature of one version of a spec."""

    spec: Spec
    version: str
    choices: tuple[Choice, ...]
    note: str = ""

    @property
    def issues(self) -> int:
        """Return about how many issues the chosen sizes take."""
        return sum(choice.size.issues for choice in self.choices)


def scope_path(app: Path) -> Path:
    """Return where an app keeps the choices as data."""
    return spec_path(app).with_name("scope.json")


def as_data(scope: Scope) -> dict[str, Any]:
    """Return the choices for other scripts. The spec's own words stay in the spec."""
    return {
        "spec": scope.version,
        "features": [
            {"id": choice.feature.id, "size": choice.stop, "note": choice.note}
            for choice in scope.choices
        ],
        "note": scope.note,
    }
