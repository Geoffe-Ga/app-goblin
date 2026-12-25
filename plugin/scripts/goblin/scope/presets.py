"""Keep sets of sizes under a name, so another app can start from them.

They're in the person's private repo, beside the list of their apps. A preset names
features by their IDs, and an app has the ones that its own spec gives the same ID.
"""

import json
import re
from dataclasses import dataclass
from typing import Any

from goblin.decide.page import write_data
from goblin.decide.sheet import ID
from goblin.github.client import Client, HelperError
from goblin.scope.choices import Choice, Scope, change
from goblin.spec.data import Spec
from goblin.spec.stops import STOPS
from goblin.spec.words import one_line
from goblin.status.files import read_file, save_file
from goblin.status.registry import find_home, open_home, open_or_make_home

PRESETS_FILE = "presets.json"
LONGEST_NAME = 60

# The size of each feature by its ID, under the name of each preset.
Sizes = dict[str, str]
Presets = dict[str, Sizes]


class PresetError(HelperError):
    """Nothing was saved or loaded, and this says why."""


@dataclass(frozen=True)
class Loaded:
    """The sizes for this app, and the features that it hasn't got."""

    scope: Scope
    skipped: tuple[str, ...]


def save_preset(client: Client, name: str, scope: Scope, *, replace: bool) -> str:
    """Save the sizes that were chosen, and return the name they're under.

    Args:
        client: Sends the requests.
        name: What the person calls it.
        scope: The sizes. One that nobody touched counts too, as the plan has it.
        replace: Take the place of the preset that has the name now.

    Raises:
        PresetError: The name can't be used, or another preset has it.
        HelperError: GitHub failed, or the private repo can't be used.
    """
    name = one_line(name)
    if not name or len(name) > LONGEST_NAME:
        raise PresetError(f"Give it a name of {LONGEST_NAME} characters at most.")
    home = find_home(client)
    open_or_make_home(client, home)
    presets, version = _read(client, home)
    taken = _find(presets, name)
    if taken and not replace:
        raise PresetError(
            f'There\'s a preset called "{taken}" already. Ask whether this one takes '
            "its place, and add --replace after their yes."
        )
    sizes = {choice.feature.id: choice.stop for choice in scope.choices}
    kept = {each: held for each, held in presets.items() if each != taken}
    text = write_data({"presets": kept | {name: sizes}})
    why = "Save a preset for the scope"
    save_file(client, home, PRESETS_FILE, text.encode(), version, why)
    return name


def read_presets(client: Client) -> Presets:
    """Return every preset, in the order they were saved.

    Raises:
        ListOutOfReachError: There's no private repo yet, or no access to it.
        PresetError: What was saved can't be read.
        HelperError: GitHub failed, or the repo isn't private.
    """
    home = find_home(client)
    open_home(client, home)
    return _read(client, home)[0]


def load_preset(presets: Presets, name: str, before: Scope) -> Loaded:
    """Return the scope with each size from a preset that fits this app.

    Raises:
        PresetError: There's no such preset, or this app has none of its features.
    """
    sizes = _pick(presets, one_line(name))
    known = {feature.id for feature in before.spec.features}
    if known.isdisjoint(sizes):
        raise PresetError(
            f'This app has none of the features in "{name}", so nothing changed.'
        )
    scope = before
    for feature in filter(known.__contains__, sizes):
        scope = change(scope, feature, sizes[feature])
    return Loaded(scope, tuple(each for each in sizes if each not in known))


def start_scope(spec: Spec) -> Scope:
    """Return the sizes that stand before anyone chooses one."""
    return Scope(
        spec,
        tuple(
            Choice(
                each,
                spec.now(each) if spec.is_in_code else each.pick,
                is_chosen=False,
            )
            for each in spec.features
        ),
    )


def _pick(presets: Presets, name: str) -> Sizes:
    """Return the sizes in a preset, or say which ones there are."""
    found = _find(presets, name)
    if found is None:
        there = ", ".join(f'"{each}"' for each in presets) or "none yet"
        raise PresetError(f'There\'s no preset called "{name}". There are: {there}.')
    return presets[found]


def _find(presets: Presets, name: str) -> str | None:
    """Return a preset's own spelling of a name. Capitals make no difference."""
    return next((each for each in presets if each.lower() == name.lower()), None)


def _read(client: Client, home: str) -> tuple[Presets, str | None]:
    """Return what was saved, and the version that a change has to name."""
    found = read_file(client, home, PRESETS_FILE)
    if found is None:
        return {}, None
    held, version = found
    presets = _understand(held)
    if presets is None:
        raise PresetError(
            f"{PRESETS_FILE} in {home} is damaged. Bring back an earlier version from "
            "its history on GitHub, or delete it and save each preset again."
        )
    return presets, version


def _understand(held: bytes) -> Presets | None:
    """Return the presets in the file, or None when any part of it is wrong."""
    try:
        presets = json.loads(held)["presets"]
        is_sound = all(map(_is_sound, presets.values()))
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return None
    return presets if is_sound else None


def _is_sound(sizes: dict[Any, Any]) -> bool:
    """Say whether a preset gives each feature one of the five sizes."""
    return all(
        re.fullmatch(ID, feature) and stop in STOPS for feature, stop in sizes.items()
    )
