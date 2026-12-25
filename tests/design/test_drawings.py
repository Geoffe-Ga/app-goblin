"""An app gets pictures of its own, and everyone hears what they show."""

import re
from pathlib import Path
from xml.etree import ElementTree

import design
import pytest
from goblin.design.drawings import HEADER, ICONS, MADE, ArtworkError, draw_all
from goblin.design.kit import PAIRS, Kit, kit_file, make_kit, write_kit
from goblin.design.page import SHAPES, TEXT

SVG = "{http://www.w3.org/2000/svg}"
KIT = make_kit("#ffd400", "#0a2540")
FILES = [
    *(ICONS, "nothing-yet.svg", "no-results.svg", "all-done.svg", "went-wrong.svg"),
    HEADER,
]


def pictures(kit: Kit = KIT, app: str = "Sample salon") -> dict[str, str]:
    """Return what each file holds."""
    return {drawing.file: drawing.markup for drawing in draw_all(kit, app)}


def with_corner(size: int) -> Kit:
    """Return the kit of a brand with corners like these."""
    kit = make_kit("#ffd400")
    kit.buttons["corner"] = size
    return kit


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Return the folder of an app that has a kit."""
    kit_file(tmp_path).parent.mkdir(parents=True)
    kit_file(tmp_path).write_text(write_kit(KIT), encoding="utf-8")
    (tmp_path / "art").mkdir()
    return tmp_path


def draw(app: Path, to: str = "art", name: str = "Sample salon") -> int:
    """Draw the pictures of an app."""
    return design.main(
        ["draw", "--folder", str(app), "--app", name, "--to", str(app / to)]
    )


def test_every_picture_has_words_for_a_screen_reader() -> None:
    """Someone who can't see a picture still hears what it shows."""
    for name, markup in pictures().items():
        root = ElementTree.fromstring(markup)
        icons = [*root.iter(f"{SVG}symbol")]
        for picture in icons if name == ICONS else [root]:
            assert (picture.findtext(f"{SVG}title") or "").strip(), name


def test_the_pictures_are_plain_shapes_and_nothing_from_elsewhere() -> None:
    """A picture, a font or an address inside one could be someone else's work."""
    for markup in pictures().values():
        root = ElementTree.fromstring(markup)
        kinds = {each.tag.removeprefix(SVG) for each in root.iter()}
        assert kinds <= {"svg", "symbol", "title", "style", "path"}
        assert not re.search(r"href|url\(|@import", markup)


def test_a_picture_holds_the_kits_colors_in_light_and_in_dark() -> None:
    """A phone in dark mode gets the dark ones."""
    markup = pictures()["all-done.svg"]
    light, dark = markup.split("@media (prefers-color-scheme: dark)")

    assert f".line-act{{stroke:{KIT.colors['light']['act']}}}" in light
    assert f".fill-brand-soft{{fill:{KIT.colors['light']['brand-soft']}}}" in light
    assert f".line-act{{stroke:{KIT.colors['dark']['act']}}}" in dark
    assert '<path class="line-act"' in dark


def test_the_lines_use_colors_that_were_measured() -> None:
    """The kit makes sure that these can be seen on the soft ones."""
    drawn = {
        color
        for markup in pictures().values()
        for color in re.findall(r'class="line-([\w-]+)"', markup)
    }

    assert drawn
    assert drawn <= {*PAIRS[TEXT], *PAIRS[SHAPES]}


def test_an_icon_takes_the_color_of_the_words_around_it() -> None:
    """On a button, it has to be as light as the button's own words."""
    root = ElementTree.fromstring(pictures()[ICONS])

    assert {it.get("stroke") for it in root.iter(f"{SVG}symbol")} == {"currentColor"}
    assert "#" not in pictures()[ICONS].removeprefix(MADE)


def test_each_app_gets_a_header_of_its_own() -> None:
    """The same name gives the same one again, however it's typed."""
    header = pictures()[HEADER]

    assert pictures(app=" sample  SALON ")[HEADER] == header
    assert pictures(app="Pet pals")[HEADER] != header


@pytest.mark.parametrize(
    ("corner", "ends", "line"), [(6, "round", "Q"), (5, "square", "L")]
)
def test_the_lines_are_as_round_as_the_brand(corner: int, ends: str, line: str) -> None:
    """A brand with sharp buttons gets sharp hills and sharp icons."""
    drawn = pictures(with_corner(corner))

    assert f'stroke-linecap="{ends}"' in drawn[ICONS]
    assert f'stroke-linecap="{ends}"' in drawn["no-results.svg"]
    hills = re.findall(r'd="(M0 320V[^"]+)"', drawn[HEADER])
    assert len(hills) == 3
    for hill in hills:
        assert re.sub(r"[^A-Z]", "", hill).strip("MV") == line * (5 + (line == "L"))
        # Each row reaches the other side of the page.
        assert re.search(r"[ L]1200 \d+V320z$", hill)


def test_the_script_writes_them_and_says_how_to_use_them(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The words go along, and the header is marked as decoration."""
    assert draw(app) == 0

    said = capsys.readouterr().out
    assert {path.name for path in (app / "art").iterdir()} == {*FILES}
    assert 'aria-label="Home"><use href="icons.svg#home"/></svg>' in said
    assert "Icons: home, search, menu," in said
    assert (
        '<img src="no-results.svg" width="240" height="180" '
        'alt="A magnifying glass over an empty page">'
    ) in said
    assert '<img src="header.svg" width="1200" height="320" alt="">' in said
    assert 'aria-hidden="true"' in said


def test_a_new_kit_draws_over_the_old_pictures(app: Path) -> None:
    """One change in the kit reaches the pictures too."""
    assert draw(app) == 0
    old = (app / "art/all-done.svg").read_text(encoding="utf-8")
    kit_file(app).write_text(write_kit(make_kit("#c8102e")), encoding="utf-8")

    assert draw(app) == 0

    assert (app / "art/all-done.svg").read_text(encoding="utf-8") != old


def test_never_writes_over_someone_elses_picture(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Then none of the others is written either."""
    theirs = app / "art" / HEADER
    theirs.write_text("<svg/>", encoding="utf-8")

    assert draw(app) == 1

    assert capsys.readouterr().err == (
        f"{theirs} isn't one of these pictures. Pick another folder.\n"
    )
    assert [*(app / "art").iterdir()] == [theirs]
    assert theirs.read_text(encoding="utf-8") == "<svg/>"


def test_says_which_folder_is_missing(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A typing mistake shouldn't make a new folder."""
    assert draw(app, to="nowhere") == 1

    assert f"{app / 'nowhere'} isn't there." in capsys.readouterr().err


def test_an_app_needs_a_name() -> None:
    """The header comes from it."""
    with pytest.raises(ArtworkError, match="needs a name"):
        draw_all(KIT, "  ")
