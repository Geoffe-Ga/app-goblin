"""What a person chose on the scope slider, and the data it's kept in."""

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from goblin.spec.data import Feature, Size, Spec, SpecError, spec_path
from goblin.spec.stops import STOPS

NO_WORDS = "Say what was done about the note, in a sentence."
NO_NOTE = "They wrote nothing {}, so there's nothing to settle."


@dataclass(frozen=True)
class Choice:
    """The size that one feature gets, and what the person wrote beside it.

    A settled note says what was done about it. It's changed when the feature
    got other sizes after they chose.

    Nobody touched it while is_chosen is false. It stands where the slider started
    then: at the goblin's pick, or at what the app does today.
    """

    feature: Feature
    stop: str
    note: str = ""
    is_chosen: bool = True
    settled: str = ""
    is_changed: bool = False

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
    choices: tuple[Choice, ...]
    note: str = ""
    settled: str = ""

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
        "features": [
            {
                "id": choice.feature.id,
                "size": choice.stop,
                "chosen": choice.is_chosen,
                "note": choice.note,
                "settled": choice.settled,
                "changed": choice.is_changed,
                "version": scope.spec.version_of(choice.feature),
            }
            for choice in scope.choices
        ],
        "note": scope.note,
        "settled": scope.settled,
    }


def read_scope(app: Path, spec: Spec, changed: tuple[str, ...] = ()) -> Scope:
    """Return the choices that were saved.

    The sizes of a changed feature may be other ones than they chose from. The choice
    says so then.

    Raises:
        SpecError: There are none, they don't fit the spec as it is now, or a changed ID
            is one that no feature has.
        OSError: They can't be read.
    """
    for each in changed:
        _check_id(spec, each)
    path = scope_path(app)
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
        stale = _find_stale(held, spec)
        scope = _build(held, spec, stale)
    except FileNotFoundError as error:
        raise SpecError(f"There's no {path}. Nobody chose the sizes yet.") from error
    except (ValueError, KeyError, TypeError) as error:
        raise SpecError(f"{path} can't be read: {error!r}") from error
    sized = tuple(choice.feature for choice in scope.choices)
    if stale - {*changed} or sized != spec.features:
        raise SpecError(
            f"{path} doesn't fit the spec as it is now. Make the slider again and ask "
            "them to choose again."
        )
    return scope


def _find_stale(held: dict[str, Any], spec: Spec) -> set[str]:
    """Return the ID of each feature whose sizes changed since they chose."""
    versions = {feature.id: spec.version_of(feature) for feature in spec.features}
    return {
        each["id"]
        for each in held["features"]
        if each["version"] != versions[each["id"]]
    }


def _build(held: dict[str, Any], spec: Spec, stale: set[str]) -> Scope:
    """Turn the saved data into the choices."""
    features = {feature.id: feature for feature in spec.features}
    return Scope(
        spec=spec,
        choices=tuple(
            Choice(
                feature=features[each["id"]],
                stop=_known(each["size"]),
                note=str(each["note"]),
                is_chosen=each["chosen"] is True,
                settled=str(each["settled"]),
                is_changed=each["id"] in stale or each.get("changed") is True,
            )
            for each in held["features"]
        ),
        note=str(held["note"]),
        settled=str(held["settled"]),
    )


def change(scope: Scope, feature: str, stop: str) -> Scope:
    """Return the scope with another size for one feature.

    Raises:
        SpecError: No feature has that ID.
    """
    _check_id(scope.spec, feature)
    choices = tuple(
        (
            replace(each, stop=stop, is_chosen=True, is_changed=False)
            if each.feature.id == feature
            else each
        )
        for each in scope.choices
    )
    return replace(scope, choices=choices)


def settle(scope: Scope, feature: str | None, how: str) -> Scope:
    """Return the scope with what was done about a note.

    It's the note beside one feature, or the one below them all.

    Raises:
        SpecError: No feature has that ID, there's no such note, or it doesn't say how.
    """
    if not how:
        raise SpecError(NO_WORDS)
    if feature is None:
        if not scope.note:
            raise SpecError(NO_NOTE.format("below the sliders"))
        return replace(scope, settled=how)
    _check_id(scope.spec, feature)
    choices = []
    for each in scope.choices:
        if each.feature.id != feature:
            choices.append(each)
        elif each.note:
            choices.append(replace(each, settled=how))
        else:
            raise SpecError(NO_NOTE.format(f"beside {each.feature.name}"))
    return replace(scope, choices=tuple(choices))


def _check_id(spec: Spec, feature: str) -> None:
    """Refuse an ID that no feature has."""
    known = [each.id for each in spec.features]
    if feature not in known:
        raise SpecError(
            f"No feature is called {feature}. There are: {', '.join(known)}."
        )


def _known(stop: str) -> str:
    """Return a size, if it's one of the five."""
    return STOPS[STOPS.index(stop)]
