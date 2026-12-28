"""What a person chose on the scope slider, and the data it's kept in."""

import json
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from goblin.spec.data import Feature, Size, Spec, SpecError, spec_path
from goblin.spec.stops import STOPS

NO_WORDS = "Say what was done about the note, in a sentence."
NO_WAIT = "Say what it waits for, in their words, like: until I say so."
NOT_IN = "{0.name} isn't in this version, so there's nothing to put on hold."
NOT_HELD = "{0.name} isn't on hold."
NO_NOTE = "They wrote nothing {}, so there's nothing to settle."
SAFE = "doesn't fit the spec as it is now. The sizes they chose are safe in it."
OTHER_SIZES = (
    "The sizes of these changed: {names}. If that only does what they asked for, run "
    "scope.py settle or change with {options}. Every choice then stays, and you say "
    "what's new when you ask for the yes. If not, take the change back, or ask them "
    "which size they want now and set it with change."
)
NEW = (
    "These are new, so nobody chose a size: {names}. Show them the sizes in the chat, "
    "and set what they choose with scope.py change --feature ID --size SIZE. Name them "
    "all in one command, with a size after each."
)
GONE = (
    "They chose a size for these, and spec.json doesn't have them anymore: {names}. "
    "Put them back. What they don't want gets the size Skeletal."
)
START_AGAIN = "Make the slider again and ask them to choose again."


@dataclass(frozen=True)
class Choice:
    """The size that one feature gets, and what the person wrote beside it.

    A settled note says what was done about it. It's changed when the feature
    got other sizes after they chose.

    Nobody touched it while is_chosen is false. It stands where the slider started
    then: at the goblin's pick, or at what the app does today.

    One that waits is in the plan, and nothing of it starts before the person says so.
    The words say until when.
    """

    feature: Feature
    stop: str
    note: str = ""
    is_chosen: bool = True
    settled: str = ""
    is_changed: bool = False
    waits: str = ""

    @property
    def is_in(self) -> bool:
        """Say whether the chosen size puts anything of the feature in the app."""
        return any(size.adds for size in self.kept)

    @property
    def is_on_hold(self) -> bool:
        """Say whether it's in the plan and waits for the person's word."""
        return bool(self.waits) and self.is_in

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
                "waits": choice.waits,
                "version": scope.spec.version_of(choice.feature),
            }
            for choice in scope.choices
        ],
        "note": scope.note,
        "settled": scope.settled,
    }


def read_scope(
    app: Path, spec: Spec, changed: tuple[str, ...] = (), added: tuple[str, ...] = ()
) -> Scope:
    """Return the choices that were saved.

    The sizes of a changed feature may be other ones than they chose from. The choice
    says so then. An added feature may have no choice yet. It stands at the goblin's
    pick until the caller gives it a size.

    Raises:
        SpecError: There are none, they don't fit the spec as it is now, or a changed or
            added ID is one that no feature has.
        OSError: They can't be read.
    """
    for each in (*changed, *added):
        _check_id(spec, each)
    path = scope_path(app)
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
        problems = [*_find_misfits(held, spec, {*changed}, {*added})]
        scope = _build(held, spec)
    except FileNotFoundError as error:
        raise SpecError(f"There's no {path}. Nobody chose the sizes yet.") from error
    except (ValueError, KeyError, TypeError) as error:
        raise SpecError(f"{path} can't be read: {error!r}") from error
    if problems:
        raise SpecError("\n- ".join([f"{path} {SAFE}", *problems]))
    return scope


def _find_misfits(
    held: dict[str, Any], spec: Spec, changed: set[str], added: set[str]
) -> Iterator[str]:
    """Say what keeps the choices from fitting, and what to do about each."""
    chosen = {each["id"]: each["version"] for each in held["features"]}
    if len(chosen) < len(held["features"]):
        yield f"A feature is in it twice. {START_AGAIN}"
    if gone := sorted(chosen.keys() - {feature.id for feature in spec.features}):
        yield GONE.format(names=", ".join(gone))
    if new := [each for each in spec.features if each.id not in {*chosen, *added}]:
        yield NEW.format(names=_name(new))
    versions = chosen | dict.fromkeys(changed)
    if stale := _find_stale(versions, spec):
        options = " ".join(f"--changed {each.id}" for each in stale)
        yield OTHER_SIZES.format(names=_name(stale), options=options)


def _find_stale(versions: dict[str, Any], spec: Spec) -> list[Feature]:
    """Return each feature with other sizes than they chose from.

    A version of None is one that the caller knows about.
    """
    return [
        each
        for each in spec.features
        if versions.get(each.id) not in {None, spec.version_of(each)}
    ]


def _name(features: list[Feature]) -> str:
    """Name features the way people see them, with the ID that a command takes."""
    return ", ".join(f"{each.name} ({each.id})" for each in features)


def _build(held: dict[str, Any], spec: Spec) -> Scope:
    """Turn the saved data into the choices, in the order of the spec."""
    saved = {each["id"]: each for each in held["features"]}
    return Scope(
        spec=spec,
        choices=tuple(
            _build_choice(feature, saved.get(feature.id), spec.version_of(feature))
            for feature in spec.features
        ),
        note=str(held["note"]),
        settled=str(held["settled"]),
    )


def _build_choice(
    feature: Feature, held: dict[str, Any] | None, version: str
) -> Choice:
    """Turn what was saved about one feature into a choice."""
    if held is None:
        return Choice(feature, feature.pick, is_chosen=False)
    return Choice(
        feature=feature,
        stop=_known(held["size"]),
        note=str(held["note"]),
        is_chosen=held["chosen"] is True,
        settled=str(held["settled"]),
        is_changed=held["version"] != version or held.get("changed") is True,
        waits=str(held.get("waits", "")),
    )


def keep_holds(app: Path, scope: Scope) -> Scope:
    """Return new choices with what was on hold before. No slider shows that.

    Raises:
        OSError: The older choices can't be read.
    """
    path = scope_path(app)
    if not path.is_file():
        return scope
    try:
        held = json.loads(path.read_text(encoding="utf-8"))["features"]
        waits = {each["id"]: str(each.get("waits", "")) for each in held}
    except (ValueError, KeyError, TypeError, AttributeError):
        # The new choices replace a damaged file, as they always did.
        return scope
    choices = (
        replace(each, waits=waits.get(each.feature.id, "")) for each in scope.choices
    )
    return replace(scope, choices=tuple(choices))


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


def hold(scope: Scope, feature: str, until: str) -> Scope:
    """Return the scope with a feature that waits for the person's word.

    Raises:
        SpecError: No feature has that ID, it isn't in this version, or nothing says
            what it waits for.
    """
    choice = _find(scope, feature)
    if not until:
        raise SpecError(NO_WAIT)
    if not choice.is_in:
        raise SpecError(NOT_IN.format(choice.feature))
    return _put(scope, replace(choice, waits=until))


def go(scope: Scope, feature: str) -> Scope:
    """Return the scope with a feature that no longer waits.

    Raises:
        SpecError: No feature has that ID, or it isn't on hold.
    """
    choice = _find(scope, feature)
    if not choice.waits:
        raise SpecError(NOT_HELD.format(choice.feature))
    return _put(scope, replace(choice, waits=""))


def _find(scope: Scope, feature: str) -> Choice:
    """Return the choice for a feature, by its ID."""
    _check_id(scope.spec, feature)
    return next(each for each in scope.choices if each.feature.id == feature)


def _put(scope: Scope, choice: Choice) -> Scope:
    """Return the scope with one choice in place of the one for that feature."""
    choices = (
        choice if each.feature.id == choice.feature.id else each
        for each in scope.choices
    )
    return replace(scope, choices=tuple(choices))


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
