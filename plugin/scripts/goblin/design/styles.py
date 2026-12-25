"""Find what a sample would show without it having been measured.

A color or a height that's written into the styles, and not into the page's
data, reaches the person unchecked. So does a pair of colors that the data
doesn't list.
"""

import re
from collections.abc import Iterable, Iterator
from itertools import product

from goblin.design.page import SMALLEST, TEXT, Page, Pair

RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
NAME = re.compile(r"var\(--([\w-]+)")
PAINT = re.compile(r"--|(?:.*color|background.*|border.*|outline.*|fill|stroke)$")
HEIGHT = re.compile(r"(?:min-|max-)?(?:height|block-size)$")
WIDTH = re.compile(r"(?:min-|max-)?(?:width|inline-size)$")
PIXELS = re.compile(r"([\d.]+)px")
INLINE = re.compile(r"\b(?:fill|stroke|style)=([\"'])(.*?)\1", re.IGNORECASE)
# Every color that CSS knows by a word.
WORDS = """
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue
blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue
cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey
darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon
darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet
deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen
fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew
hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon
lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey
lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey
lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine
mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen
mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite
navy oldlace olive olivedrab orange orangered orchid palegoldenrod palegreen
paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple
rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell
sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan
teal thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen
"""
RAW = re.compile(
    r"#[0-9a-f]{3,8}\b"
    r"|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix|light-dark)\("
    rf"|(?<![\w-])(?:{'|'.join(WORDS.split())})(?![\w-])",
    re.IGNORECASE,
)

Rule = tuple[str, dict[str, str]]


def check_styles(page: Page) -> Iterator[str]:
    """Go through every rule of the samples, then through the markup."""
    names = {name for look in page.looks for name in (*look.colors, *look.sizes)}
    rules = [
        (" ".join(selector.split()), _declarations(body))
        for selector, body in RULE.findall(page.styles)
    ]
    for where, styles in rules:
        yield from _check_paint(where, styles, names)
        yield from _check_words(where, styles, page.pairs[TEXT])
    for control, size in page.controls.items():
        yield from _check_control(control, size, rules)
    for found in INLINE.finditer(page.markup):
        if raw := RAW.search(found[2]):
            line = page.markup.count("\n", 0, found.start()) + 1
            yield f'"{found[2]}" on line {line} has a color of its own, {raw[0]}.'


def _declarations(body: str) -> dict[str, str]:
    """Split the inside of a rule into its properties. The last of each counts."""
    pairs = (part.partition(":") for part in body.split(";"))
    return {
        name.strip().lower(): " ".join(value.split())
        for name, colon, value in pairs
        if colon
    }


def _check_paint(
    where: str, styles: dict[str, str], known: Iterable[str]
) -> Iterator[str]:
    """Refuse a color that the data doesn't hold, and one that hides the data's."""
    names = {*known}
    for style, value in styles.items():
        if style.removeprefix("--") in names and style.startswith("--"):
            yield f"{where} sets {style} again. Set it in the data."
        if PAINT.match(style) and (raw := RAW.search(value)):
            yield f"{where} has a color of its own, {raw[0]}. Name it in the data."


def _check_words(
    where: str, styles: dict[str, str], pairs: Iterable[Pair]
) -> Iterator[str]:
    """Make sure that the words this rule can hold are in a pair that was measured."""
    measured = {*pairs}
    fronts = NAME.findall(styles.get("color", ""))
    backs = NAME.findall(
        " ".join((styles.get("background", ""), styles.get("background-color", "")))
    )
    for front, back in product(fronts, backs):
        if (front, back) not in measured:
            yield f"{where} puts {front} on {back}. Add that to the text pairs."
    # With one of the two, the other comes from somewhere else in the page.
    if not backs:
        for front in sorted({*fronts} - {pair[0] for pair in measured}):
            yield f"{where} writes in {front}. Add what's behind it to the text pairs."
    if not fronts and "::" not in where:
        for back in sorted({*backs} - {pair[1] for pair in measured}):
            yield f"{where} is filled with {back}. Add what's on it to the text pairs."


def _check_control(control: str, size: str, rules: list[Rule]) -> Iterator[str]:
    """Make sure that a control takes its height from the data, and only there."""
    own = [(where, styles) for where, styles in rules if _is_about(where, control)]
    for where, styles in own:
        yield from _check_height(where, styles, size)
    if not any(styles.get("min-height") == f"var(--{size})" for _, styles in own):
        yield f".{control} has no min-height of var(--{size}) in the samples."


def _is_about(where: str, control: str) -> bool:
    """Say whether a selector styles this control, or only mentions it."""
    ends = [part.split()[-1] for part in where.split(",") if part.split()]
    # A pseudo-element is drawn inside the control, so it has a size of its own.
    solid = " ".join(end for end in ends if "::" not in end)
    return control in re.findall(r"\.([\w-]+)", solid)


def _check_height(where: str, styles: dict[str, str], size: str) -> Iterator[str]:
    """Refuse a height that isn't from the data, and a width under a finger's."""
    for style, value in styles.items():
        narrow = WIDTH.match(style) and PIXELS.fullmatch(value)
        if narrow and float(narrow[1]) < SMALLEST:
            yield f"{where} sets {style} to {value}. A finger needs {SMALLEST}."
        if HEIGHT.match(style) and value != f"var(--{size})":
            yield f"{where} sets {style} to {value}. Use var(--{size})."
