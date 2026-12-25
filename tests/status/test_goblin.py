"""Test the goblin's two drawings: the whole one, and the one for small places."""

import re
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree

import pytest
from goblin.design.checks import NEEDED, contrast
from goblin.design.page import SHAPES, TEXT
from goblin.status.board import GOBLIN, TEMPLATE, write_page

from tests.status.page_reader import PageReader, read_colors

ICON = GOBLIN.with_name("icon.svg")
DRAWINGS = [GOBLIN, ICON]
SVG = "{http://www.w3.org/2000/svg}"
SKIN, INK = "#f6cb35", "#1f1c17"
NOTHING = {"summary": "No app yet.", "apps": [], "unreadable": []}


def read_paint(drawing: Path) -> set[str]:
    """Return every color that a drawing uses."""
    marks = ElementTree.fromstring(drawing.read_text(encoding="utf-8")).iter()
    paint = {mark.get(kind, "none") for mark in marks for kind in ("fill", "stroke")}
    return paint - {"none"}


@pytest.mark.parametrize("drawing", DRAWINGS, ids=lambda drawing: drawing.stem)
def test_a_drawing_is_only_shapes(drawing: Path) -> None:
    """It goes into a page as it is, so it can't hold a script, a link or an id."""
    marks = list(ElementTree.fromstring(drawing.read_text(encoding="utf-8")).iter())

    assert {mark.tag.removeprefix(SVG) for mark in marks} <= {
        *("svg", "title", "g"),
        *("path", "circle", "rect"),
    }
    assert not {name for mark in marks for name in mark.attrib} & {"id", "style"}
    assert [mark.text for mark in marks if mark.tag == f"{SVG}title"] == ["App Goblin"]


@pytest.mark.parametrize("drawing", DRAWINGS, ids=lambda drawing: drawing.stem)
def test_the_goblin_is_yellow_with_dark_lines(drawing: Path) -> None:
    """White on yellow can't be read, so every line on it is dark."""
    assert {SKIN, INK} <= read_paint(drawing)
    assert contrast(INK, SKIN) >= NEEDED[TEXT]


def test_the_icon_stands_out_on_its_own_ground() -> None:
    """It's square, and its yellow can be told from the blue behind it."""
    icon = ElementTree.fromstring(ICON.read_text(encoding="utf-8"))
    ground = icon.find(f"{SVG}rect")

    assert icon.get("viewBox") == "0 0 128 128"
    assert ground is not None
    assert contrast(SKIN, ground.get("fill", "")) >= NEEDED[SHAPES]


def test_no_line_in_the_icon_is_too_thin_for_32_pixels() -> None:
    """A line much thinner than a pixel blurs, so the icon has few and thick ones."""
    icon = ICON.read_text(encoding="utf-8")
    scale = float(re.findall(r"scale\(([\d.]+)\)", icon)[0])
    widths = [float(width) for width in re.findall(r'stroke-width="([\d.]+)"', icon)]

    assert min(widths) * scale * 32 / 128 > 0.85


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_status_page_shows_the_goblin(theme: str) -> None:
    """Its dark line parts it from the yellow band, and nothing is read out."""
    page = write_page(NOTHING, datetime(2026, 1, 2, tzinfo=UTC))
    colors = read_colors(TEMPLATE.read_text(encoding="utf-8"))[theme]

    assert contrast(INK, colors["mark"]) >= NEEDED[SHAPES]
    assert 'stroke="currentColor"' in page
    assert "App Goblin" not in PageReader(page).words
