"""Turn a spec into the scope slider's input, so nobody types it again."""

import re
from itertools import chain
from pathlib import Path
from typing import Any

from goblin.decide.page import write_data, write_together
from goblin.scope.words import MATTER_MOST, UNIT, UNIT_MEANS, count
from goblin.spec.data import Feature, Spec, SpecError, spec_path
from goblin.spec.gaps import not_attacked
from goblin.spec.page import (
    NOTHING,
    page_path,
    say_pick,
    say_unknown,
    version_of,
    write_page,
)
from goblin.spec.stops import STOPS
from goblin.state.look import PLANNING_FOLDER

# The slider's own words for where a feature came from.
ORIGINS = {"asked": "asked", "needed": "implied", "added": "surfaced"}
LONGEST_NAME = 50


def save_slider_input(app: Path, spec: Spec, out: Path) -> None:
    """Write the file that the scope slider's builder reads.

    Raises:
        SpecError: It would land in the app's folder, the page isn't made from this
            data, or the draft wasn't attacked from every side.
        OSError: A file can't be read or written.
    """
    if out.resolve().is_relative_to(app.resolve()):
        raise SpecError(
            f"{out} is in the app's folder, where it could replace a planning file. "
            "Put the sheet somewhere else. It can be made again at any time."
        )
    page = write_page(spec)
    path = page_path(app)
    if not path.is_file() or path.read_text(encoding="utf-8") != page:
        raise SpecError(
            f"{path} isn't made from {spec_path(app).name} as it is now. "
            'Run "write" first, so they size what they can read.'
        )
    if missing := not_attacked(spec.gaps):
        raise SpecError(
            f"Nobody has looked yet for: {', '.join(missing)}. Attack the draft from "
            'each side first, and put what stays open in "gaps".'
        )
    idea = path.with_name("IDEA.md").read_text(encoding="utf-8")
    held = export(spec, idea, version_of(page))
    write_together({out: write_data(held)})


def export(spec: Spec, idea: str, version: str) -> dict[str, Any]:
    """Return the slider's input. It comes back with the version in the brief."""
    return {
        "id": _name_the_sheet(spec.title),
        "title": spec.title,
        "stage": "planned",
        "source": f"The idea and the interview, from {PLANNING_FOLDER}/IDEA.md",
        "work": f"The full spec in {PLANNING_FOLDER}/SPEC.md, version {version}",
        "unit": UNIT,
        "first": MATTER_MOST,
        "ask": idea,
        "summary": (
            f"{spec.summary} The spec is wide on purpose, about "
            f"{count(spec.widest)}. Every slider starts at App Goblin's pick, about "
            f"{spec.picked} in all. {UNIT_MEANS}"
        ),
        "unsure": [
            "Every size is a guess. Nothing is built yet.",
            *(say_unknown(fact) for fact in spec.facts if not fact.is_known),
            *chain.from_iterable(spec.gaps.values()),
        ],
        "features": [_export_feature(feature) for feature in spec.features],
    }


def _export_feature(feature: Feature) -> dict[str, Any]:
    """Return one feature the way the slider reads it."""
    held = {
        "id": feature.id,
        "name": feature.name,
        "origin": ORIGINS[feature.origin],
        "asked": STOPS.index(feature.asks_for) + 1,
        "now": len(STOPS),
        "pick": STOPS.index(feature.pick) + 1,
        "basis": f"{say_pick(feature)} Each size is a guess.",
        "needs": [
            {
                "id": need.feature,
                "from": STOPS.index(need.since) + 1,
                "at": STOPS.index(need.at_least) + 1,
                "why": need.why,
            }
            for need in feature.needs
        ],
        "levels": export_sizes(feature),
    }
    return held | {"quote": feature.quote} if feature.quote else held


def export_sizes(feature: Feature) -> list[dict[str, Any]]:
    """Return the five sizes. Each one says that it holds the smaller ones."""
    levels = []
    before = ""
    for stop, size in zip(STOPS, feature.sizes, strict=True):
        adds = " ".join(size.adds)
        level = {"scope": f"{before}{adds}" if adds else NOTHING, "size": size.issues}
        levels.append(level | {"risk": size.risk} if size.risk else level)
        if adds:
            before = f"Everything in {stop}, and: "
    return levels


def _name_the_sheet(title: str) -> str:
    """Return an ID that stays the same, because the page saves choices under it."""
    name = re.sub(r"[^a-z0-9]+", "-", title.lower())[:LONGEST_NAME].strip("-")
    return f"{name or 'app'}-scope"
