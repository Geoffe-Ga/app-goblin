"""Put a brand's kit on a starting point, as the first option of its questions."""

from typing import Any
from urllib.parse import quote_plus

from goblin.design.kit import DARK, LIGHT, Kit, font_stack

OWN = "brand"
# What the samples call the colors that the kit names after the brand.
SAMPLE_NAMES = {"brand-soft": "pic1", "brand": "pic2", "accent": "pic3"}
OPTIONS = {
    "color": (
        "Your brand",
        "Your own colors, with one that's easy to read for words and buttons.",
        "The colors in docs/goblin/kit.json.",
    ),
    "font": (
        "Your letters",
        "The fonts of your brand. A plain one stands in where the page can't get them.",
        "The letters in docs/goblin/kit.json.",
    ),
    "shape": (
        "Your buttons",
        "The size, the corners and the room around things from your kit.",
        "The buttons and the spacing in docs/goblin/kit.json.",
    ),
}
# One link for each font and weight, so that one that Google doesn't have can't
# stop the others.
OWN_FONTS = "own fonts"
GOOGLE = "https://fonts.googleapis.com/css2?family="


def wear(kit: Kit, held: dict[str, Any], styles: str) -> tuple[dict[str, Any], str]:
    """Return a starting point's data and styles with the kit in them."""
    names = [name for name in ("headings", "words") if kit.letters[name]]
    asked = {"color", "shape", *(["font"] if names else [])}
    questions = [
        (
            question | {"options": [_option(question["id"]), *question["options"]]}
            if question["id"] in asked
            else question
        )
        for question in held["questions"]
    ]
    looks = [
        *held["looks"],
        {"when": {"color": OWN}, "colors": _rename(kit.colors[LIGHT])},
        {"when": {"color": OWN, "theme": DARK}, "colors": _rename(kit.colors[DARK])},
        {"when": {"shape": OWN}, "sizes": {"button": kit.buttons["height"]}},
    ]
    keep = [*held["keep"], *_voice(kit.voice)]
    fonts = [GOOGLE + quote_plus(kit.letters[name]) for name in names]
    if kit.letters["headings"]:
        fonts.append(f"{fonts[0]}:wght@{kit.letters['headings weight']}")
    changed = {"questions": questions, "looks": looks, "keep": keep, OWN_FONTS: fonts}
    return held | changed, styles + _styles(kit)


def _option(question: str) -> dict[str, str]:
    """Return the kit's own option for a question."""
    name, about, spec = OPTIONS[question]
    return {"id": OWN, "name": name, "about": about, "spec": spec}


def _rename(colors: dict[str, str]) -> dict[str, str]:
    """Call the kit's colors what the samples call them."""
    return {SAMPLE_NAMES.get(name, name): color for name, color in colors.items()}


def _voice(voice: dict[str, list[str]]) -> list[str]:
    """Say how the words should sound, as far as the kit knows."""
    return [
        f"The app {what} {', '.join(words)}." for what, words in voice.items() if words
    ]


def _styles(kit: Kit) -> str:
    """Return the styles that go with the kit's options."""
    corner, room = kit.buttons["corner"], kit.spacing["medium"]
    letters = (
        f".w[data-font={OWN}]{{--fh:{font_stack(kit.letters['headings'])};"
        f"--fb:{font_stack(kit.letters['words'])};"
        f"--hw:{kit.letters['headings weight']}}}\n"
    )
    return (
        f"{letters}.w[data-shape={OWN}]{{--r:{corner}px;--rb:{corner}px}}\n"
        f".w[data-shape={OWN}] .pad{{gap:{room}px;padding-inline:{room}px}}\n"
    )
