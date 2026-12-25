"""Say what a color can be used for, and find one that words can wear.

A brand color stays exactly as it is. When words in it couldn't be read, it
keeps its place in shapes and buttons, and a darker or lighter version of the
same color does the talking.
"""

from colorsys import hls_to_rgb, rgb_to_hls
from dataclasses import dataclass
from itertools import chain

from goblin.design.checks import NEEDED, contrast
from goblin.design.page import SHAPES, TEXT

WHITE, BLACK = "#ffffff", "#000000"
STEPS = 200


@dataclass(frozen=True)
class Uses:
    """What one color can do on one page color.

    "on" is for words on top of the color, like the label of a button.
    """

    color: str
    words: str
    edges: str
    on: str


def find_uses(color: str, page: str) -> Uses:
    """Return the color, and its nearest version for each use that it fails."""
    return Uses(
        color=color,
        words=partner(color, page, NEEDED[TEXT]),
        edges=partner(color, page, NEEDED[SHAPES]),
        on=max((WHITE, BLACK), key=lambda label: contrast(label, color)),
    )


def partner(color: str, page: str, needed: float) -> str:
    """Return the nearest version of a color that can be told from the page.

    Only its lightness moves, so it still looks like the brand.
    """
    red, green, blue = (int(color[at : at + 2], 16) / 255 for at in (1, 3, 5))
    hue, light, strength = rgb_to_hls(red, green, blue)
    end = 0.0 if contrast(page, BLACK) > contrast(page, WHITE) else 1.0
    steps = (light + (end - light) * step / STEPS for step in range(1, STEPS + 1))
    shades = (write_color(*hls_to_rgb(hue, moved, strength)) for moved in steps)
    return next(
        (shade for shade in chain((color,), shades) if contrast(shade, page) >= needed),
        BLACK if end == 0 else WHITE,
    )


def write_color(red: float, green: float, blue: float) -> str:
    """Write a color, given as shares of 1, the way that pages do."""
    return "#" + "".join(f"{round(share * 255):02x}" for share in (red, green, blue))
