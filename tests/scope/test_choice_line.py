"""One line at the top of the brief holds every choice, and it's enough alone."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.scope.conftest import apply, drop_line, find_line, page

SLIDER = Path(__file__).parents[2] / "plugin/skills/scope-slider/assets/template.html"
NAMES = ("SPEC.md", "SCOPE.md", "scope.json")
START = "<!-- scope-slider-choices sheet=choir-songbook-scope -->"


def change_line(line: str, edit: Callable[[Any], object]) -> str:
    """Return the line with other data in it."""
    held = json.loads(line.removeprefix("<!-- choices ").removesuffix(" -->"))
    edit(held)
    return f"<!-- choices {json.dumps(held)} -->"


@pytest.mark.parametrize("before", ["", f"{START}\n"])
def test_the_line_alone_makes_the_same_plan(
    app: Path, brief: str, before: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A brief can be too long to copy, and one wrong word in it would stop it."""
    assert apply(app, drop_line(brief)) == 0
    whole = {name: page(app, name) for name in NAMES}
    said = capsys.readouterr().out

    assert apply(app, f"{before}{find_line(brief)}\n") == 0

    assert {name: page(app, name) for name in NAMES} == whole
    assert said.endswith(capsys.readouterr().out)


def test_words_beside_the_line_are_handed_back(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """People add things to a paste, and nobody would hear of them."""
    assert apply(app, f"Here you go!\n{find_line(brief)}\nMake it blue.") == 0

    assert capsys.readouterr().out.endswith(
        "This was in the paste too, and it isn't saved anywhere:\n"
        "- Here you go!\n- Make it blue.\n"
    )


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (lambda held: held.update(work="A spec, version 0abc"), "about version 0abc"),
        (lambda held: held.update(work="A spec"), "doesn't say which version"),
        (lambda held: held.update(total=9), "said 9 pieces of work, and the sizes"),
        (lambda held: held["features"].pop(), "says nothing about Printing."),
        (lambda held: held["features"].append(held["features"][0]), "brief twice"),
        (
            lambda held: held["features"][0].update(id="song"),
            'nothing that fits "song"',
        ),
        (lambda held: held["features"][0].update(stop=0), "is damaged. Copy it again"),
        (lambda held: held["features"][0].update(stop=6), "is damaged"),
        (lambda held: held["features"][0].update(stop=True), "is damaged"),
        (lambda held: held["features"][0].update(note=None), "is damaged"),
        (lambda held: held["features"][2].update(untouched="no"), "is damaged"),
        (lambda held: held.pop("notes"), "is damaged"),
        (lambda held: held.update(features=["songs"]), "is damaged"),
    ],
)
def test_a_line_that_does_not_fit_changes_nothing(
    app: Path,
    brief: str,
    capsys: pytest.CaptureFixture[str],
    edit: Callable[[Any], object],
    reason: str,
) -> None:
    """Alone, it's checked like the whole brief."""
    before = page(app, "SPEC.md")

    assert apply(app, change_line(find_line(brief), edit)) == 1

    assert reason in capsys.readouterr().err
    assert page(app, "SPEC.md") == before


def test_half_a_line_and_two_lines_are_refused(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both leave a choice open."""
    line = find_line(brief)
    assert apply(app, line[:-40]) == 1
    assert "This isn't a brief from the scope slider." in capsys.readouterr().err

    assert apply(app, line.replace('"total":8,', '"total":8')) == 1
    assert "is damaged" in capsys.readouterr().err

    assert apply(app, f"{line}\n{line}") == 1
    assert "two briefs here" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("old", "new", "name"),
    [
        ('"id":"print","stop":5,"untouched":true', '"id":"print","stop":5', "Printing"),
        ("Reviewer note: not me\n", "Reviewer note: me\n", "The song list"),
        ("We sing on Tuesdays.\n", "We sing on Mondays.\n", "the note below"),
    ],
)
def test_a_line_and_words_that_differ_need_an_answer(
    app: Path,
    brief: str,
    capsys: pytest.CaptureFixture[str],
    old: str,
    new: str,
    name: str,
) -> None:
    """Somebody changed one of the two, and only they know which one is right."""
    assert brief.count(old) == 1

    assert apply(app, brief.replace(old, new)) == 1

    said = capsys.readouterr().err
    assert f"one of them was changed: {name}" in said
    assert "Ask them which one is right." in said


def test_a_rare_line_break_in_a_note_does_not_cut_the_line(
    app: Path, brief: str
) -> None:
    """Some editors put one in, and JSON doesn't escape it."""
    note = "We sing\u2028on Tuesdays."
    line = find_line(brief).replace("We sing on Tuesdays.", note)

    assert apply(app, line) == 0

    assert "on Tuesdays." in page(app, "SCOPE.md")


def test_the_slider_still_writes_the_line_this_reads() -> None:
    """The line was recorded once. These words tie it to the page we ship."""
    template = SLIDER.read_text(encoding="utf-8")
    [made] = re.findall(r"function choicesAsData\(\) \{.*?\n  \}", template, re.DOTALL)

    for words in (
        "work: oneLine(DATA.work)",
        "total: ",
        "id: f.id, stop: target(f)",
        "held.untouched = true",
        "held.note = noteOf(f)",
        "notes: state.notes.trim()",
        '"<!-- choices " + JSON.stringify(data)',
    ):
        assert words in made, words
    assert '" -->\\n" + choicesAsData() + "\\n# Resize the scope of: "' in template
