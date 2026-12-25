"""Add to the choices the goblin made by itself, and change one of them."""

from dataclasses import replace
from pathlib import Path

from goblin.decide.block import describe
from goblin.decide.defaults import (
    FEATURE,
    FEATURE_PREFIX,
    NUMBERED,
    Default,
    check_whole,
    load_defaults,
    write_files,
)
from goblin.decide.page import read_page, write_together
from goblin.decide.sheet import DecisionsError
from goblin.decide.unsettled import Asked, find_one, list_decisions
from goblin.spec.data import SpecError, read_spec, spec_path


def add_default(app: Path, default: Default) -> str:
    """List one more choice, and return what to say about it.

    Raises:
        DecisionsError: A part of it is missing, or a name is taken or unknown.
        OSError: A file can't be read or written.
    """
    check_whole(default)
    known = load_defaults(app)
    asked = list_decisions(app)
    if default.id in {each.id for each in known}:
        raise DecisionsError(f"{default.id} is listed. Use change-default for it.")
    if any(each.is_called(default.id) for each in asked):
        raise DecisionsError(f"A sheet already asks about {default.id}.")
    names = tuple(_find_what_rests(app, name, asked) for name in default.matters_for)
    listed = replace(default, matters_for=names)
    _write(app, [*known, listed])
    return f"Listed. {listed.title}: {listed.choice}"


def _find_what_rests(app: Path, name: str, asked: list[Asked]) -> str:
    """Return the full name of a decision or a feature.

    Raises:
        DecisionsError: There's no such thing, or it could be either one.
    """
    if NUMBERED.fullmatch(name):
        return name
    feature = f"{FEATURE_PREFIX}{name.removeprefix(FEATURE_PREFIX)}"
    is_feature = feature in _list_features(app)
    is_decision = any(each.is_called(name) for each in asked)
    if is_feature and is_decision:
        decision = find_one(asked, name).name
        raise DecisionsError(f"Say which one: {decision}, {feature}.")
    if is_decision:
        return find_one(asked, name).name
    if is_feature:
        return feature
    raise DecisionsError(
        f"No sheet asks about {name}, and the spec has no feature with that ID."
    )


def _list_features(app: Path) -> set[str]:
    """Return the features in the spec's data, or none before it's written."""
    if not spec_path(app).exists():
        return set()
    try:
        return {f"{FEATURE_PREFIX}{each.id}" for each in read_spec(app).features}
    except SpecError as error:
        raise DecisionsError(str(error)) from error


def change_default(app: Path, name: str, choice: str, reason: str) -> str:
    """Record another choice, and return only what has to be asked again.

    Raises:
        DecisionsError: There's no such choice, or a part is missing.
        OSError: A file can't be read or written.
    """
    known = load_defaults(app)
    old = _find_default(known, name)
    asked = [each for each in list_decisions(app) if each.name in old.matters_for]
    again = _find_what_to_ask(old, choice, asked)
    new = replace(old, choice=choice, reason=reason, ask_again=again)
    check_whole(new)
    _write(app, [new if each is old else each for each in known])
    return _say_changed(old, new, asked)


def _find_default(known: list[Default], name: str) -> Default:
    """Return the choice with this ID."""
    found = [each for each in known if each.id == name]
    if not found:
        raise DecisionsError(f"The goblin made no choice called {name}.")
    return found[0]


def _find_what_to_ask(old: Default, choice: str, asked: list[Asked]) -> dict[str, str]:
    """Return the decisions to ask again, each with the choice it was made under.

    One that already waits keeps the first of them. One that was made under this
    very choice has nothing to wait for.
    """
    made = {each.name: old.choice for each in asked if each.answer.is_settled}
    waiting = made | old.ask_again
    return {name: was for name, was in waiting.items() if was != choice}


def _say_changed(old: Default, new: Default, asked: list[Asked]) -> str:
    """Say what rests on a choice that changed."""
    lines = [f"Changed. {new.title}: {new.choice}. It was {old.choice}."]
    if again := [each for each in asked if each.name in new.ask_again]:
        lines.append("Ask about these again before work that depends on them:")
        lines += [
            f"- {each.decision.title} ({each.name}): they chose "
            f"{describe(each.answer, each.decision)} when it was "
            f"{new.ask_again[each.name]}."
            for each in again
        ]
    if features := [
        name.removeprefix(FEATURE_PREFIX)
        for name in new.matters_for
        if FEATURE.fullmatch(name)
    ]:
        lines.append(f"Read these parts of the spec again: {', '.join(features)}.")
    if len(lines) == 1:
        lines.append("Nothing has to be asked again.")
    return "\n".join(lines)


def _write(app: Path, defaults: list[Default]) -> None:
    """Save the list and the part of the page that shows it."""
    write_together(write_files(app, read_page(app), defaults))
