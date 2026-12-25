"""Keep a brand in one small file that the app and the samples share.

docs/goblin/kit.json holds the colors in light and in dark, the letters, the
spacing, the buttons and the voice. The app gets it as a style sheet of tokens,
and a design page gets it as its first options. So one color is changed in one
place. plugin/design/kit/base.json holds what a new kit starts with.

"brand" is the brand's own color, as it is. "act" is for words and buttons: the
brand's color if it can be read, or else its second color, or else a version of
the first that can.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from goblin.design.checks import NEEDED, contrast
from goblin.design.page import HEX, SHAPES, SMALLEST, TEXT
from goblin.design.partners import BLACK, WHITE, find_uses, partner, write_color
from goblin.state.look import PLANNING_FOLDER

NAME = "kit.json"
BASE = Path(__file__).resolve().parents[3] / "design" / "kit" / "base.json"
LIGHT, DARK = "light", "dark"
# What sits on what, wherever the kit is worn.
PAIRS = {
    TEXT: {
        "ink": ("paper", "surface", "wash", "panel"),
        "muted": ("paper", "surface", "wash"),
        "act": ("paper", "surface", "wash"),
        "on": ("act",),
    },
    SHAPES: {
        "line": ("paper", "surface", "wash"),
        "act": ("panel", "brand-soft"),
    },
}
COLORS = (
    *("paper", "surface", "wash", "panel", "ink", "muted", "line", "act", "on"),
    *("brand", "brand-soft", "accent"),
)
# How much of the brand is mixed into the page, by name.
TINTS = {"paper": 0.04, "surface": 0.0, "wash": 0.2, "panel": 0.11, "brand-soft": 0.45}
DARK_TINTS = TINTS | {"paper": 0.06, "surface": 0.12, "panel": 0.17}
NIGHT = "#101010"
NO_KIT = "{} isn't there. Start a kit first, with the kit command."
FONT = re.compile(r"[A-Za-z0-9][A-Za-z0-9 -]{0,39}")
FALLBACK = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
MADE = "/* Made from docs/goblin/kit.json. Change that file, then make this again. */"
FIX = f"Change the first one of each pair in {PLANNING_FOLDER}/{NAME} until it passes."

Colors = dict[str, str]


class KitError(Exception):
    """The kit can't be used as it is. The message says what to change."""


@dataclass(frozen=True)
class Kit:
    """A brand, as an app wears it."""

    colors: dict[str, Colors]
    letters: dict[str, Any]
    spacing: dict[str, int]
    buttons: dict[str, int]
    voice: dict[str, list[str]]


def make_kit(brand: str, accent: str = "", **letters: str) -> Kit:
    """Build a kit around one color, so that every pair in it can be read.

    Raises:
        KitError: A color or the name of a font can't be used.
    """
    accent = accent or brand
    for color in (brand, accent):
        _check_color("The color", color)
    base = json.loads(BASE.read_text(encoding="utf-8"))
    base["letters"] |= {name: font for name, font in letters.items() if font}
    colors = {
        LIGHT: _mix_colors(brand, accent, WHITE, TINTS),
        DARK: _mix_colors(brand, accent, NIGHT, DARK_TINTS),
    }
    return check_kit(Kit(colors=colors, **base))


def kit_file(folder: Path) -> Path:
    """Return where an app keeps its kit."""
    return folder / PLANNING_FOLDER / NAME


def read_kit(path: Path) -> Kit:
    """Read a kit that a person may have changed by hand.

    Raises:
        KitError: Something is missing, or can't be read or pressed.
        OSError: The file can't be opened.
    """
    try:
        return check_kit(Kit(**json.loads(path.read_text(encoding="utf-8"))))
    except FileNotFoundError as error:
        raise KitError(NO_KIT.format(path)) from error
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise KitError(f"{path} is damaged: {error!r}") from error


def write_kit(kit: Kit) -> str:
    """Return a kit the way it's kept in its file."""
    return json.dumps(asdict(kit), indent=2, ensure_ascii=False) + "\n"


def check_kit(kit: Kit) -> Kit:
    """Return the kit, once everything in it can be used.

    Raises:
        KitError: The message names every problem.
    """
    for theme in (LIGHT, DARK):
        for name in COLORS:
            _check_color(f"{name} in {theme}", kit.colors[theme][name])
    _check_values(kit)
    if problems := [*_find_problems(kit)]:
        raise KitError("\n".join((*problems, FIX)))
    return kit


def write_tokens(kit: Kit) -> str:
    """Return the style sheet that the app's own styles take their values from."""
    light = [
        *_color_lines(kit.colors[LIGHT]),
        *(
            f"--font-{name}: {font_stack(kit.letters[name])};"
            for name in ("headings", "words")
        ),
        f"--weight-headings: {kit.letters['headings weight']};",
        *(f"--space-{name}: {size}px;" for name, size in kit.spacing.items()),
        *(f"--button-{name}: {size}px;" for name, size in kit.buttons.items()),
    ]
    dark = _color_lines(kit.colors[DARK])
    return "\n".join(
        (
            MADE,
            ":root {",
            "  color-scheme: light dark;",
            *(f"  {line}" for line in light),
            "}",
            "",
            "@media (prefers-color-scheme: dark) {",
            "  :root {",
            *(f"    {line}" for line in dark),
            "  }",
            "}",
            "",
        )
    )


def font_stack(font: str) -> str:
    """Return a font with what stands in for it until it has loaded."""
    return f'"{font}", {FALLBACK}' if font else FALLBACK


def _color_lines(colors: Colors) -> list[str]:
    """Return a token for each color."""
    return [f"--color-{name}: {colors[name]};" for name in COLORS]


def _check_color(what: str, color: Any) -> None:
    """Refuse a color that can't be measured."""
    if not isinstance(color, str) or not HEX.fullmatch(color):
        raise KitError(f"{what} should look like #1a2b3c, and it's {color!r}.")


def _check_values(kit: Kit) -> None:
    """Refuse a font, a number or a list of words that isn't one."""
    for font in (kit.letters["headings"], kit.letters["words"]):
        if font and not FONT.fullmatch(font):
            raise KitError(f"{font!r} isn't the name of a font.")
    numbers = kit.spacing | kit.buttons | {"weight": kit.letters["headings weight"]}
    for name, number in numbers.items():
        whole = isinstance(number, int) and not isinstance(number, bool)
        if not whole or number < 0:
            raise KitError(f"{name} should be a whole number, and it's {number!r}.")
    for what, words in kit.voice.items():
        if not _are_words(words):
            raise KitError(f"{what} should be a list of words, and it's {words!r}.")


def _are_words(held: Any) -> bool:
    """Say whether this is a list with only text in it."""
    return isinstance(held, list) and all(isinstance(it, str) for it in held)


def _find_problems(kit: Kit) -> Iterator[str]:
    """Name each pair that can't be told apart, and each control that's too small."""
    for theme, colors in kit.colors.items():
        for kind, pairs in PAIRS.items():
            for front, backs in pairs.items():
                for back in backs:
                    found = contrast(colors[front], colors[back])
                    if found < NEEDED[kind]:
                        yield (
                            f"{front} on {back} in {theme} is {int(found * 100) / 100} "
                            f"to 1. For {kind}, it needs {NEEDED[kind]}."
                        )
    for name in ("height", "smallest"):
        if kit.buttons[name] < SMALLEST:
            yield f"{name} is {kit.buttons[name]} pixels. A finger needs {SMALLEST}."


def _mix_colors(brand: str, accent: str, page: str, tints: dict[str, float]) -> Colors:
    """Work every color of one theme out from the brand's own."""
    colors = {name: _mix(brand, page, share) for name, share in tints.items()}
    far = BLACK if page == WHITE else WHITE
    ink = _mix(brand, far, 0.12)
    colors |= {"ink": ink, "muted": _mix(ink, page, 0.68), "line": _mix(ink, page, 0.5)}
    colors |= {"act": _pick_act(brand, accent, colors)}
    colors |= {"brand": brand, "accent": accent}
    for kind, pairs in PAIRS.items():
        for front, backs in pairs.items():
            for back in () if front == "on" else backs:
                colors[front] = partner(colors[front], colors[back], NEEDED[kind])
    colors["on"] = find_uses(colors["act"], page).on
    return {name: colors[name] for name in COLORS}


def _pick_act(brand: str, accent: str, colors: Colors) -> str:
    """Return the color for words and buttons to start from.

    A second color that reads well beats a brand color that has to turn muddy.
    """
    for color in (brand, accent):
        found = (contrast(color, colors[back]) for back in PAIRS[TEXT]["act"])
        if min(found) >= NEEDED[TEXT]:
            return color
    return brand


def _mix(one: str, other: str, share: float) -> str:
    """Return a color with this much of the first in it."""
    first, second = (bytes.fromhex(color[1:]) for color in (one, other))
    red, green, blue = (
        (a * share + b * (1 - share)) / 255 for a, b in zip(first, second, strict=True)
    )
    return write_color(red, green, blue)
