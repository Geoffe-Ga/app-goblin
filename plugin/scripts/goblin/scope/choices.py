"""What a person chose on the scope slider, and the data it's kept in."""

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from goblin.spec.data import Feature, Size, Spec, SpecError, spec_path
from goblin.spec.page import version_of, write_page
from goblin.spec.stops import STOPS


@dataclass(frozen=True)
class Choice:
    """The size that one feature gets, and what the person wrote beside it.

    Nobody touched it while is_chosen is false. It stands where the slider started
    then: at the goblin's pick, or at what the app does today.
    """

    feature: Feature
    stop: str
    note: str = ""
    is_chosen: bool = True

    @property
    def size(self) -> Size:
        """Return the chosen size."""
        return self.feature.sizes[STOPS.index(self.stop)]

    @property
    def kept(self) -> tuple[Size, ...]:
        """Return the chosen size and the smaller ones, which it holds."""
        return self.feature.sizes[: STOPS.index(self.stop) + 1]

    @property
    def there(self) -> tuple[Size, ...]:
        """Return the sizes that the app has today. A new app has none."""
        today = self.feature.today
        return self.feature.sizes[: STOPS.index(today.size) + 1] if today else ()

    @property
    def leaving(self) -> tuple[Size, ...]:
        """Return the sizes that the app has today and that weren't kept."""
        return self.there[len(self.kept) :]

    @property
    def cut(self) -> tuple[Size, ...]:
        """Return the bigger sizes, except for what the app has already."""
        return self.feature.sizes[max(len(self.kept), len(self.there)) :]

    @property
    def to_build(self) -> int:
        """Return about how many issues it takes from here."""
        built = self.there[-1].issues if self.there else 0
        return max(0, self.size.issues - built)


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
            {
                "id": choice.feature.id,
                "size": choice.stop,
                "chosen": choice.is_chosen,
                "note": choice.note,
            }
            for choice in scope.choices
        ],
        "note": scope.note,
    }


def read_scope(app: Path, spec: Spec) -> Scope:
    """Return the choices that were saved.

    Raises:
        SpecError: There are none, or they don't fit the spec as it is now.
        OSError: They can't be read.
    """
    path = scope_path(app)
    version = version_of(write_page(spec))
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
        features = {feature.id: feature for feature in spec.features}
        scope = Scope(
            spec=spec,
            version=held["spec"],
            choices=tuple(
                Choice(
                    feature=features[each["id"]],
                    stop=_known(each["size"]),
                    note=str(each["note"]),
                    is_chosen=each["chosen"] is True,
                )
                for each in held["features"]
            ),
            note=str(held["note"]),
        )
    except FileNotFoundError as error:
        raise SpecError(f"There's no {path}. Nobody chose the sizes yet.") from error
    except (ValueError, KeyError, TypeError) as error:
        raise SpecError(f"{path} can't be read: {error!r}") from error
    sized = tuple(choice.feature for choice in scope.choices)
    if version != scope.version or sized != spec.features:
        raise SpecError(
            f"{path} doesn't fit the spec as it is now. Make the slider again and ask "
            "them to choose again."
        )
    return scope


def change(scope: Scope, feature: str, stop: str) -> Scope:
    """Return the scope with another size for one feature.

    Raises:
        SpecError: No feature has that ID.
    """
    known = [choice.feature.id for choice in scope.choices]
    if feature not in known:
        raise SpecError(
            f"No feature is called {feature}. There are: {', '.join(known)}."
        )
    choices = tuple(
        replace(each, stop=stop, is_chosen=True) if each.feature.id == feature else each
        for each in scope.choices
    )
    return replace(scope, choices=choices)


def _known(stop: str) -> str:
    """Return a size, if it's one of the five."""
    return STOPS[STOPS.index(stop)]
