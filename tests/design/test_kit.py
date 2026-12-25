"""One file holds the brand, and the app and the samples both follow it."""

import json
import re
from pathlib import Path
from typing import Any

import design
import pytest
from goblin.design.checks import find_problems
from goblin.design.kit import (
    COLORS,
    MADE,
    KitError,
    make_kit,
    read_kit,
    write_kit,
    write_tokens,
)
from goblin.design.page import read_page
from goblin.design.starters import build_page, kinds

YELLOW = "#ffd400"
BRANDS = (
    *(YELLOW, "#c8102e", "#0a2540", "#00a86b", "#8a2be2", "#7fffd4"),
    *("#000000", "#ffffff", "#808080", "#ffe4e1", "#ff00ff"),
)


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Return the folder of an app that has a plan."""
    (tmp_path / "docs/goblin").mkdir(parents=True)
    return tmp_path


def start(app: Path, *more: str) -> int:
    """Start a kit from yellow."""
    return design.main(["kit", "--folder", str(app), "--brand", YELLOW, *more])


def change(app: Path, part: str, name: str, value: object) -> None:
    """Change the kit by hand, the way a person would."""
    path = app / "docs/goblin/kit.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    (held["colors"][part] if part in held["colors"] else held[part])[name] = value
    path.write_text(json.dumps(held), encoding="utf-8")


def looks(page: str) -> dict[str, Any]:
    """Return the data that a page draws its samples from."""
    block = re.search(r'id="looks">(.*?)</script>', page, re.DOTALL)
    assert block
    data: dict[str, Any] = json.loads(block[1])
    return data


def test_one_change_reaches_the_samples_and_the_app(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody has to change a color in two places."""
    sheet, page = app / "tokens.css", app / "design.html"
    kit = app / "docs/goblin/kit.json"
    tokens = ["tokens", "--folder", str(app), "--css", str(sheet)]
    assert start(app) == 0
    assert capsys.readouterr().out.startswith(f"Wrote {kit}\nFill in the voice")
    assert design.main(tokens) == 0
    before = sheet.read_text(encoding="utf-8")

    change(app, "light", "act", "#123456")

    assert design.main(tokens) == 0
    after = sheet.read_text(encoding="utf-8")
    assert {*after.splitlines()} - {*before.splitlines()} == {"  --color-act: #123456;"}
    built = ["start", "shop", "--app", "Our app", "--page", str(page)]
    assert design.main([*built, "--kit", str(kit)]) == 0
    colors = [look for look in looks(page.read_text("utf-8"))["looks"] if look["when"]]
    assert {"color": "brand"} in [look["when"] for look in colors]
    (own,) = (look for look in colors if look["when"] == {"color": "brand"})
    assert own["colors"]["act"] == "#123456"
    assert design.main(["check", str(page)]) == 0


@pytest.mark.parametrize("brand", BRANDS)
@pytest.mark.parametrize("kind", kinds())
def test_any_brand_can_be_read_in_every_starting_point(brand: str, kind: str) -> None:
    """The brand's own color stays as it is, and the rest is worked out around it."""
    kit = make_kit(brand, headings="Rubik", words="Karla")

    page = read_page(build_page(kind, "Our app", kit=kit))

    assert not find_problems(page)
    assert {kit.colors[theme]["brand"] for theme in ("light", "dark")} == {brand}


@pytest.mark.parametrize(
    ("accent", "light", "dark"),
    [
        ("#0a2540", "#0a2540", YELLOW),
        ("#ffaa00", "#866f00", YELLOW),
        ("", "#866f00", YELLOW),
    ],
)
def test_words_and_buttons_get_the_color_that_reads_best(
    accent: str, light: str, dark: str
) -> None:
    """Yellow works on a dark page. On a light one, the second color steps in."""
    kit = make_kit(YELLOW, accent)

    assert (kit.colors["light"]["act"], kit.colors["dark"]["act"]) == (light, dark)


def test_the_kit_comes_first_on_the_page() -> None:
    """It's the suggested look, and the others are still there to compare."""
    kit = make_kit(YELLOW, "#0a2540", headings="Rubik")
    kit.voice["sounds"].extend(["calm", "dry"])

    page = build_page("booking", "Our app", kit=kit)
    block = re.search(r'id="questions">(.*?)</script>', page, re.DOTALL)
    assert block
    held = json.loads(block[1])

    first = {it["id"]: it["options"][0]["id"] for it in held["questions"]}
    assert {name for name, option in first.items() if option == "brand"} == {
        *("font", "color", "shape")
    }
    assert held["keep"][-1] == "The app sounds calm, dry."
    assert '.w[data-font=brand]{--fh:"Rubik", system-ui' in page
    assert ".w[data-shape=brand] .pad{gap:16px;padding-inline:16px}" in page
    assert page.count('<link rel="stylesheet"') == 3
    assert 'css2?family=Rubik">' in page
    assert 'css2?family=Rubik:wght@700">' in page
    (dark,) = (
        look["colors"]
        for look in looks(page)["looks"]
        if look["when"] == {"color": "brand", "theme": "dark"}
    )
    assert (dark["pic2"], dark["pic3"]) == (YELLOW, "#0a2540")


def test_a_kit_without_fonts_leaves_the_letters_open() -> None:
    """The person picks some on the page."""
    page = build_page("tool", "Our app", kit=make_kit(YELLOW))

    assert '"Your brand"' in page
    assert '"Your letters"' not in page
    assert page.count('<link rel="stylesheet"') == 1


def test_the_tokens_hold_everything_a_style_can_use() -> None:
    """The voice is for people and for Claude, so it isn't a token."""
    sheet = write_tokens(make_kit(YELLOW, words="Karla"))
    light, dark = sheet.split("@media (prefers-color-scheme: dark)")

    assert sheet.startswith(f"{MADE}\n:root {{\n  color-scheme: light dark;\n")
    for part in (light, dark):
        assert re.findall(r"--color-([\w-]+): #[0-9a-f]{6};", part) == [*COLORS]
    assert '  --font-words: "Karla", system-ui, -apple-system,' in light
    assert "  --font-headings: system-ui, -apple-system," in light
    assert "  --weight-headings: 700;\n  --space-small: 8px;\n" in light
    assert "  --button-height: 48px;\n  --button-smallest: 44px;\n" in light
    assert light.count("{") == light.count("}") == 1
    assert dark.count("{") == dark.count("}") == 2


def test_a_kit_reads_back_as_it_was_written(tmp_path: Path) -> None:
    """The file is the only copy."""
    kit = make_kit("#c8102e", headings="Rubik")
    (tmp_path / "kit.json").write_text(write_kit(kit), encoding="utf-8")

    assert read_kit(tmp_path / "kit.json") == kit


@pytest.mark.parametrize("kind", kinds())
def test_the_brand_comes_first_wherever_the_kit_has_a_say(kind: str) -> None:
    """A starting point without one of these questions would drop part of it."""
    page = build_page(kind, "Our app", kit=make_kit(YELLOW, headings="Rubik"))
    held = re.search(r'id="questions">(.*?)</script>', page, re.DOTALL)
    assert held
    first = {
        question["id"]: question["options"][0]["name"]
        for question in json.loads(held[1])["questions"]
    }

    assert first["color"] == "Your brand"
    assert first["font"] == "Your letters"
    assert first["shape"] == "Your buttons"


def test_letters_for_the_words_alone_ask_for_no_weight() -> None:
    """The weight in the kit is about the headings."""
    page = build_page("shop", "Our app", kit=make_kit(YELLOW, words="Karla"))

    assert 'css2?family=Karla">' in page
    assert ":wght@700" not in page


def test_a_folder_that_is_not_there_is_named(
    tmp_path: Path, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Python's own words for it help nobody."""
    assert start(tmp_path / "elsewhere") == 1
    assert "docs/goblin isn't there. Check the path" in capsys.readouterr().err

    start(app)
    given = ["tokens", "--folder", str(app), "--css", str(app / "static/tokens.css")]
    assert design.main(given) == 1
    assert "static isn't there. Check the path" in capsys.readouterr().err


def test_a_second_start_keeps_what_was_changed(app: Path) -> None:
    """The voice in it was written with the person."""
    assert start(app) == 0
    change(app, "voice", "sounds", ["calm"])

    assert start(app) == 1
    kept = read_kit(app / "docs/goblin/kit.json")
    assert kept.voice["sounds"] == ["calm"]


def test_tokens_never_replace_someone_elses_styles(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong path would wipe out the app's own style sheet."""
    sheet = app / "main.css"
    sheet.write_text("body { margin: 0 }", encoding="utf-8")
    assert start(app) == 0

    assert design.main(["tokens", "--folder", str(app), "--css", str(sheet)]) == 1
    assert "main.css holds something else." in capsys.readouterr().err
    assert sheet.read_text(encoding="utf-8") == "body { margin: 0 }"


@pytest.mark.parametrize(
    ("part", "name", "value", "said"),
    [
        ("light", "act", YELLOW, "act on paper in light is 1.4 to 1. For text, it"),
        ("dark", "line", "#222222", "line on paper in dark is 1.07 to 1. For shapes"),
        ("light", "ink", "black", "ink in light should look like #1a2b3c, and it's"),
        ("dark", "on", 7, "on in dark should look like #1a2b3c, and it's 7."),
        ("letters", "words", "x;} body{", "'x;} body{' isn't the name of a font."),
        ("buttons", "height", 40, "height is 40 pixels. A finger needs 44."),
        ("buttons", "smallest", 43, "smallest is 43 pixels. A finger needs 44."),
        ("spacing", "small", "8px", "small should be a whole number, and it's '8px'."),
        ("spacing", "large", -1, "large should be a whole number, and it's -1."),
        (
            "voice",
            "sounds",
            "calm",
            "sounds should be a list of words, and it's 'calm'",
        ),
        ("voice", "says", [7], "says should be a list of words, and it's [7]."),
        ("letters", "headings weight", True, "weight should be a whole number"),
    ],
)
def test_a_change_that_would_not_work_is_refused(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    part: str,
    name: str,
    value: object,
    said: str,
) -> None:
    """The tokens stay as they were until the kit works again."""
    assert start(app) == 0
    change(app, part, name, value)

    sheet = app / "tokens.css"
    assert design.main(["tokens", "--folder", str(app), "--css", str(sheet)]) == 1
    assert said in capsys.readouterr().err
    assert not sheet.exists()


@pytest.mark.parametrize("text", ["{", "[]", "{}", '{"colors": {}}'])
def test_a_damaged_kit_is_refused(tmp_path: Path, text: str) -> None:
    """It may have been cut short."""
    (tmp_path / "kit.json").write_text(text, encoding="utf-8")

    with pytest.raises(KitError, match=r"kit\.json is damaged"):
        read_kit(tmp_path / "kit.json")


@pytest.mark.parametrize(("brand", "accent"), [("yellow", ""), (YELLOW, "#fff")])
def test_a_kit_starts_from_colors_that_can_be_measured(brand: str, accent: str) -> None:
    """A name for a color, or a short one, is refused with an example."""
    with pytest.raises(KitError, match="The color should look like #1a2b3c"):
        make_kit(brand, accent)
