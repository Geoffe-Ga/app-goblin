"""An app that's already there starts from what it does today."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import spec
from goblin.spec.data import read_spec
from goblin.spec.page import version_of, write_page

from tests.rescue.sample import build_app
from tests.scope.conftest import HERE, apply, change, data, page

STOPS = ("Skeletal", "Lean", "Solid", "Thorough", "Bloated")
IDEA = """# The idea

> I cancel a class when the kiln breaks.

## Interview answers

- **A1. Who it's for:** Members of one pottery studio.
"""


@pytest.fixture(name="club")
def make_half_built_app(tmp_path: Path) -> Path:
    """Build the sample half-built app, and give it a spec."""
    folder = tmp_path / "kiln-club"
    folder.mkdir()
    build_app(folder)
    (folder / "docs/goblin").mkdir(parents=True)
    shutil.copy(HERE / "half_built.json", folder / "docs/goblin/spec.json")
    (folder / "docs/goblin/IDEA.md").write_text(IDEA, encoding="utf-8")
    assert spec.main(["write", "--folder", str(folder)]) == 0
    return folder


@pytest.fixture(name="choices")
def read_choices(club: Path) -> str:
    """Return what the person pastes back about the half-built app."""
    version = version_of(write_page(read_spec(club)))
    kept = HERE / "half_built.md"
    return kept.read_text(encoding="utf-8").replace("{version}", version)


def make_sheet(club: Path, *more: str) -> int:
    """Make the slider's input beside the app."""
    out = str(club.parent / "sheet.json")
    return spec.main(["slider", "--folder", str(club), "--out", out, *more])


def edit(club: Path, alter: Callable[[Any], None]) -> int:
    """Change the spec's data, and make its page."""
    held = data(club, "spec.json")
    alter({each["id"]: each for each in held["features"]})
    path = club / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")
    return spec.main(["write", "--folder", str(club)])


def test_each_slider_starts_at_what_the_app_does_today(club: Path) -> None:
    """A feature that isn't there starts at nothing, and the pick stays marked."""
    assert make_sheet(club) == 0

    sheet = json.loads((club.parent / "sheet.json").read_text(encoding="utf-8"))
    assert sheet["stage"] == "built"
    starts = {
        each["id"]: (STOPS[each["now"] - 1], STOPS[each["pick"] - 1])
        for each in sheet["features"]
    }
    assert starts == {
        "classes": ("Skeletal", "Solid"),
        "cancel": ("Solid", "Lean"),
        "waiting": ("Skeletal", "Lean"),
        "payments": ("Lean", "Lean"),
    }
    assert sheet["features"][0]["refs"] == ["src/App.tsx:15", "server/main.py"]
    assert "refs" not in sheet["features"][2]
    assert "Every slider starts at what the app does today. " in sheet["summary"]
    assert sheet["unsure"] == [
        "Every size is a guess. What the app does today was read from its code."
    ]


def test_the_full_spec_says_what_is_there_today(club: Path) -> None:
    """Whoever reads the page can look the files up."""
    text = page(club, "SPEC.md")
    assert (
        "In the app today: Skeletal, as `src/App.tsx:15`, `server/main.py` shows."
        in text
    )
    assert text.count("In the app today: ") == 3


def test_the_plan_tells_what_is_there_from_what_is_new(
    club: Path, choices: str
) -> None:
    """The person says yes to what changes, and to what goes."""
    assert apply(club, choices) == 0

    plan, _, after = page(club, "SPEC.md").partition("\n\n## What leaves the app\n\n")
    leaving, _, cuts = after.partition("\n\n## Not in this version\n\n")
    assert "about 12 pieces of work in all." in plan
    assert "so what's left to build is about 6 pieces of work." in plan
    assert (
        "- Anyone sees each class and how many places it has. *(in the app today)*\n"
        "- A class shows how many places are left.\n"
        "- A canceled class is marked, and the reason is on it.\n"
    ) in plan
    assert leaving.endswith(
        "\n\n- Canceling a class: A canceled class can be opened again."
    )
    assert "- **Canceling a class**: Everyone who booked gets a message. " in cuts
    assert "opened again" not in cuts


def test_an_untouched_size_is_no_choice_there_either(
    club: Path, choices: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """It's what the app does today, and not a pick of the goblin's."""
    apply(club, choices)

    assert "| Payments | Lean, as it is today | 2 |" in page(club, "SCOPE.md")
    assert "Where it says as it is today, " in page(club, "SCOPE.md")
    assert "so what's left to build is about 6 pieces of work." in page(
        club, "SCOPE.md"
    )
    assert "## What leaves the app\n\n" in page(club, "SCOPE.md")
    assert capsys.readouterr().out.endswith(
        "Saved in SCOPE.md and SPEC.md. The plan is about 12 pieces of work, and "
        "the full spec was about 42.\n"
        "Nobody touched these sliders, so each size is as it is today. Say so when "
        "you ask for the yes:\n"
        "- Payments (payments): Lean\n"
        "The app does this today, and it would go. Name each one when you ask for "
        "the yes:\n"
        "- Canceling a class: A canceled class can be opened again.\n"
        "They wrote this beside the sizes. Where it asks for something else, change "
        "spec.json and make the slider again:\n"
        "- Canceling a class: Only me\n"
    )


def test_a_plan_that_keeps_everything_has_nothing_leaving(
    club: Path, choices: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """One change in the chat is enough to keep it."""
    apply(club, choices)
    capsys.readouterr()

    assert change(club, "cancel", "Solid") == 0
    assert "What leaves the app" not in page(club, "SPEC.md")
    assert "it would go" not in capsys.readouterr().out


def test_a_size_below_the_ask_is_named_first(
    club: Path, choices: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Starting from today, a slider that nobody touched can fall short of the ask."""
    apply(club, choices)
    assert "falls short" not in page(club, "SCOPE.md")

    assert change(club, "classes", "Skeletal") == 0
    line = "- The class list: Skeletal, and the ask needs Lean\n"
    assert f"## What falls short of what you asked for\n\n{line}" in page(
        club, "SCOPE.md"
    )
    said = capsys.readouterr().out
    assert f"Say so first when you ask for the yes:\n{line}" in said


def test_what_is_there_and_nobody_asked_for_says_so(club: Path) -> None:
    """App Goblin didn't add it, so the page doesn't say it did."""
    today = {"size": "Lean", "seen_in": ["server/main.py"]}
    assert edit(club, lambda each: each["waiting"].update(today=today)) == 0

    text = page(club, "SPEC.md")
    assert "It's in the app already, and nobody asked for it. Its ID" in text
    assert "Added while planning." not in text


def test_a_feature_that_goes_is_not_called_unbuilt(club: Path, choices: str) -> None:
    """What's there leaves, and only the rest was never going to be built."""
    apply(club, choices)

    assert change(club, "payments", "Skeletal") == 0
    _, _, after = page(club, "SPEC.md").partition("## What leaves the app")
    leaving, _, cuts = after.partition("## Not in this version")
    assert "- Payments: Members see what they paid, " in leaving
    assert "- **Payments**: The owner corrects a payment. " in cuts


@pytest.mark.parametrize(
    "place", ["server/pay.py", "server", "../sheet.json", "/etc/hostname"]
)
def test_a_file_that_is_not_in_the_code_shows_nothing(
    club: Path, place: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A size that someone only remembers doesn't reach the slider."""
    (club.parent / "sheet.json").write_text("{}", encoding="utf-8")
    edit(club, lambda each: each["payments"]["today"].update(seen_in=[place]))

    assert make_sheet(club) == 1
    assert f"\n- Payments: {place}\n" in capsys.readouterr().err


def test_the_code_can_be_in_another_folder(club: Path) -> None:
    """The planning files may live beside the code."""
    code = club.parent / "code"
    code.mkdir()
    (club / "server").rename(code / "server")
    (club / "src").rename(code / "src")

    assert make_sheet(club) == 1
    assert make_sheet(club, "--code", str(code)) == 0


@pytest.mark.parametrize(
    ("alter", "problem"),
    [
        (
            lambda each: each["payments"]["today"].update(size="Medium"),
            'Payments, today needs a "size": Skeletal, Lean, ',
        ),
        (
            lambda each: each["payments"]["today"].update(seen_in=[]),
            'Payments, today needs "seen_in", the files that show it.',
        ),
        (
            lambda each: each["payments"].update(today="Lean"),
            "Payments, today has to be an object with named parts.",
        ),
        (
            lambda each: each["classes"].pop("today"),
            "classes isn't in the app today, so its Skeletal has to be nothing",
        ),
        (
            lambda each: each["cancel"]["today"].update(size="Skeletal"),
            "cancel is in the app today at Skeletal, and that holds nothing.",
        ),
    ],
)
def test_what_is_there_today_has_to_be_whole(
    club: Path,
    alter: Callable[[Any], None],
    problem: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The script lists what's missing, like any other part of the data."""
    assert edit(club, alter) == 1
    assert problem in capsys.readouterr().err
