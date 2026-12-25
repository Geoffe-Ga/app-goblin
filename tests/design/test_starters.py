"""Every starting point is whole, can be read and pressed, and is safe to build on."""

import json
import math
import re
from itertools import combinations
from pathlib import Path
from typing import Any

import design
import pytest
from goblin.design import picks
from goblin.design.checks import contrast, find_problems
from goblin.design.page import read_page
from goblin.design.starters import FRAME, STARTERS, StarterError, build_page, kinds

KINDS = kinds()
SWITCH = re.compile(r"\[data-(\w+)=(\w+)\]")


def held(kind: str) -> dict[str, Any]:
    """Return a kind's questions and data."""
    text = (STARTERS / kind / "starter.json").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


def styles(kind: str) -> str:
    """Return the styles that only this kind has."""
    return (STARTERS / kind / "samples.css").read_text(encoding="utf-8")


def options(kind: str) -> dict[str, list[str]]:
    """Return the options of each question."""
    return {
        question["id"]: [option["id"] for option in question["options"]]
        for question in held(kind)["questions"]
    }


def suggested_look(kind: str) -> dict[str, str]:
    """Return the colors of a kind before anyone picks, and its heading font."""
    font = options(kind)["font"][0]
    heading = re.search(rf'\[data-font={font}\]{{--fh:"([^"]+)"', styles(kind))
    assert heading
    return {**held(kind)["looks"][0]["colors"], "heading": heading[1]}


def distance(one: str, other: str) -> float:
    """Return how far apart two colors are, from 0 to 441."""
    return math.dist(bytes.fromhex(one[1:]), bytes.fromhex(other[1:]))


def test_the_common_kinds_of_apps_have_a_starting_point() -> None:
    """Each kind is a folder of its own."""
    assert kinds() == ["booking", "community", "content", "shop", "tool"]


@pytest.mark.parametrize(("one", "other"), combinations(KINDS, 2))
def test_no_two_look_alike_side_by_side(one: str, other: str) -> None:
    """Each suggests its own page, its own button color and its own letters."""
    first, second = suggested_look(one), suggested_look(other)

    assert first["heading"] != second["heading"]
    assert first["paper"] != second["paper"]
    assert distance(first["act"], second["act"]) > 60


@pytest.mark.parametrize("kind", KINDS)
def test_every_mix_passes_in_light_and_in_dark(kind: str) -> None:
    """The check tries every option with every other one."""
    page = read_page(build_page(kind, "Our app"))

    assert not find_problems(page)
    assert options(kind)["theme"] == ["light", "dark"]


@pytest.mark.parametrize("kind", KINDS)
def test_dark_is_dark_whatever_the_color(kind: str) -> None:
    """A palette that forgot its dark partner would light up the room."""
    looks = held(kind)["looks"]

    for color in options(kind)["color"]:
        for theme in ("light", "dark"):
            picked = {"color": color, "theme": theme}
            shown: dict[str, str] = {}
            for look in looks:
                if look["when"].items() <= picked.items():
                    shown |= look["colors"]
            paper, ink = (contrast(shown[it], "#000000") for it in ("paper", "ink"))
            assert (paper < ink) == (theme == "dark"), picked


@pytest.mark.parametrize("kind", KINDS)
def test_the_questions_can_be_asked_and_kept(kind: str) -> None:
    """The picks are saved by number and name, so a colon in a name would lose one."""
    questions = held(kind)["questions"]

    assert 6 <= len(questions) <= 10
    assert {"font", "color", "theme"} <= {*options(kind)}
    for question in questions:
        ids = [option["id"] for option in question["options"]]
        assert 2 <= len(ids) == len({*ids}) <= 5
        for option in question["options"]:
            line = f"1. {question['name']}: {option['name']}"
            assert picks.PICK.fullmatch(line)
            assert ":" not in question["name"]
            assert option["about"]
            assert option["spec"]


@pytest.mark.parametrize("kind", KINDS)
def test_every_option_changes_what_people_see(kind: str) -> None:
    """At most one option of a question is the plain one, with no style of its own."""
    known = options(kind)
    used = {*SWITCH.findall(styles(kind))}
    for look in held(kind)["looks"]:
        used |= {*look["when"].items()}

    assert all(option in known[question] for question, option in used)
    for question, ids in known.items():
        plain = [option for option in ids if (question, option) not in used]
        assert len(plain) <= 1, (question, plain)


@pytest.mark.parametrize("kind", KINDS)
def test_every_screen_picture_and_letter_is_there(kind: str) -> None:
    """A name that leads nowhere leaves a hole in the page."""
    page, data = build_page(kind, "Our app"), held(kind)
    screens = {screen["id"] for screen in data["screens"]}
    shown = screens | {question["sample"] for question in data["questions"]}
    ids = re.findall(r'\bid="([\w-]+)"', page)
    families = re.findall(r'--f[hb]:"([^"]+)"', styles(kind))

    assert {question["screen"] for question in data["questions"]} <= screens
    assert {f"screen-{name}" for name in shown} <= {*ids}
    assert {*re.findall(r'href="#([\w-]+)"/', page)} <= {*ids}
    assert len(ids) == len({*ids})
    assert all(f"family={name.replace(' ', '+')}" in data["fonts"] for name in families)
    assert "{{" not in page


def test_what_the_page_copies_can_be_saved() -> None:
    """The page writes these lines, and design.py save looks for them."""
    frame = (STARTERS / FRAME).read_text(encoding="utf-8")

    assert "`# ${PAGE.app} design overhaul: my picks\\n" in frame
    assert f"\\n{picks.THEIR_WORDS}${{" in frame
    assert f"\\n{picks.LAST_PART}\\n" in frame
    assert f"\\n{picks.LAST_LINE}\\n`;\n}}" in frame


def test_the_app_gets_its_own_name_and_the_name_stays_words() -> None:
    """A name is typed by a person, so it could hold anything."""
    name = "Tea & </script><b>{{looks}}"

    page = build_page("shop", f"  {name}\n")

    data = re.search(r'id="questions">(.*?)</script>', page, re.DOTALL)
    assert data
    assert json.loads(data[1])["app"] == name
    assert "<title>Tea &amp; &lt;/script&gt;&lt;b&gt;{{looks}} design choices" in page
    assert "<b>{{" not in page
    assert not find_problems(read_page(page))


def test_a_page_is_written_once_and_passes_the_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A second start would throw away what was changed since."""
    page = tmp_path / "design.html"
    start = ["start", "booking", "--app", "Our app", "--page", str(page)]

    assert design.main(start) == 0
    assert capsys.readouterr().out.startswith(f"Wrote {page}\nIts samples pass")
    assert design.main(["check", str(page)]) == 0

    page.write_text("changed", encoding="utf-8")
    assert design.main(start) == 1
    assert page.read_text(encoding="utf-8") == "changed"


@pytest.mark.parametrize(
    ("kind", "app", "said"),
    [
        ("shop", " \n", "The app needs a name."),
        ("../shop", "Our app", "There's no starting point for '../shop', only for "),
    ],
)
def test_nothing_is_written_without_a_kind_and_a_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str, app: str, said: str
) -> None:
    """The message says what's missing."""
    page = tmp_path / "design.html"

    assert design.main(["start", kind, "--app", app, "--page", str(page)]) == 1
    assert said in capsys.readouterr().err
    assert not page.exists()


@pytest.mark.parametrize("text", ["{", "[]", '{"fonts": ""}'])
def test_a_damaged_starting_point_says_what_to_do(tmp_path: Path, text: str) -> None:
    """Someone may have changed the plugin's own files."""
    (tmp_path / FRAME).write_text("{{looks}}", encoding="utf-8")
    (tmp_path / "robot").mkdir()
    for name in ("samples.css", "screens.html", "starter.json"):
        (tmp_path / "robot" / name).write_text(text, encoding="utf-8")

    with pytest.raises(StarterError, match=r"damaged: .*Remove the plugin"):
        build_page("robot", "Our app", tmp_path)
