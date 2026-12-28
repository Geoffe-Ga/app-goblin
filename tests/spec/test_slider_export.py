"""The scope slider sizes exactly what the spec says."""

import errno
import importlib.util
import json
import os
from pathlib import Path
from typing import Any

import pytest
import spec

from tests.spec.conftest import ANSWERS

BUILDER = Path(__file__).parents[2] / "plugin/skills/scope-slider/scripts/build.py"
STOPS = ("Skeletal", "Lean", "Solid", "Thorough", "Bloated")


@pytest.fixture(name="planned")
def make_planned_app(settled: Path, held: dict[str, Any]) -> Path:
    """Make an app whose spec was written."""
    added = json.loads(json.dumps(held["features"][0]))
    added |= {"id": "x", "name": "Extra", "origin": "added"}
    del added["quote"], added["asks_for"], added["carries_out"]
    held["features"].append(added | {"pick": "Skeletal"})
    save(settled, held)
    return settled


def save(app: Path, held: dict[str, Any]) -> None:
    """Save the data and make its page."""
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")
    assert spec.main(["write", "--folder", str(app)]) == 0


def make_sheet(app: Path, name: str = "sheet.json") -> int:
    """Make the slider's input beside the app, or where the name leads."""
    out = str(app.parent / name)
    return spec.main(["slider", "--folder", str(app), "--out", out])


def read_sheet(app: Path) -> dict[str, Any]:
    """Return the slider's input."""
    sheet: dict[str, Any] = json.loads(
        (app.parent / "sheet.json").read_text(encoding="utf-8")
    )
    return sheet


def build_page(app: Path) -> int:
    """Give the slider's input to its real builder."""
    found = importlib.util.spec_from_file_location("slider_builder", BUILDER)
    assert found
    assert found.loader
    builder = importlib.util.module_from_spec(found)
    found.loader.exec_module(builder)
    return int(builder.main([str(app.parent / "sheet.json")]))


def test_every_feature_and_size_matches_the_spec(
    planned: Path, held: dict[str, Any]
) -> None:
    """The same IDs, names, words and numbers, in the same order."""
    assert make_sheet(planned) == 0

    sheet = read_sheet(planned)
    assert len(sheet["features"]) == len(held["features"])
    for shown, kept in zip(sheet["features"], held["features"], strict=True):
        assert (shown["id"], shown["name"]) == (kept["id"], kept["name"])
        assert shown.get("quote") == kept.get("quote")
        assert kept["why"] in shown["basis"]
        assert f"pick is {kept['pick']}. " in shown["basis"]
        for level, size in zip(shown["levels"], kept["sizes"], strict=True):
            assert level["size"] == size["issues"]
            assert level.get("risk") == size.get("risk")
            assert level["scope"].endswith(" ".join(size["adds"]) or "Not in the app.")


def test_the_slider_knows_what_needs_what(planned: Path) -> None:
    """The page warns when a cut breaks a need, so it gets them as numbers."""
    make_sheet(planned)

    booking, staff, _ = read_sheet(planned)["features"]
    why = "The salon sets its free times there, and nobody else may."
    assert booking["needs"] == [{"id": "staff-sign-in", "from": 2, "at": 2, "why": why}]
    assert staff["needs"] == []


def test_a_need_of_the_barest_version_still_makes_a_page(
    planned: Path, held: dict[str, Any]
) -> None:
    """The page then warns at the smallest size too, and offers the one way out."""
    held["features"][0]["needs"][0]["from"] = "Skeletal"
    save(planned, held)
    make_sheet(planned)

    assert read_sheet(planned)["features"][0]["needs"][0]["from"] == 1
    assert build_page(planned) == 0


def test_the_sheet_says_what_was_asked_and_how_big_it_is(planned: Path) -> None:
    """The slider's words differ from the spec's, and the meaning doesn't."""
    make_sheet(planned)

    sheet = read_sheet(planned)
    assert sheet["ask"] == ANSWERS
    assert (sheet["id"], sheet["stage"]) == ("salon-calls-scope", "planned")
    assert "wide on purpose, about 39 pieces of work." in sheet["summary"]
    assert "at App Goblin's pick, about 13 in all." in sheet["summary"]
    assert (sheet["unit"], sheet["first"]) == ("pieces of work", 5)
    assert "A piece of work is one small change that's built" in sheet["summary"]
    assert [feature["pick"] for feature in sheet["features"]] == [3, 3, 1]
    assert [(f["origin"], f["asked"], f["now"]) for f in sheet["features"]] == [
        ("asked", 2, 5),
        ("implied", 2, 5),
        ("surfaced", 1, 5),
    ]


def test_each_size_says_that_it_holds_the_smaller_ones(planned: Path) -> None:
    """A size that starts from nothing has nothing to hold."""
    make_sheet(planned)

    booking, staff, _ = read_sheet(planned)["features"]
    starts = [level["scope"].partition(", and: ")[0] for level in booking["levels"]]
    assert starts[1:] == [f"Everything in {stop}" for stop in STOPS[:-1]]
    assert [level["scope"] for level in staff["levels"][:2]] == [
        "Not in the app.",
        "One shared sign-in for the salon.",
    ]
    assert staff["levels"][2]["scope"].startswith("Everything in Lean, and: Each ")


def test_the_sliders_own_builder_takes_it(planned: Path) -> None:
    """The real one, as the plugin ships it."""
    make_sheet(planned)

    assert build_page(planned) == 0
    page = (planned.parent / "sheet.html").read_text(encoding="utf-8")
    assert "Salon Calls" in page


def test_the_version_changes_with_the_sizes_and_not_with_the_words(
    planned: Path, held: dict[str, Any]
) -> None:
    """The brief brings it back, so choices about other sizes can be told apart."""
    make_sheet(planned)
    first = read_sheet(planned)["work"]

    save(planned, held | {"summary": "Another page.", "facts": []})
    make_sheet(planned)
    assert read_sheet(planned)["work"] == first

    held["features"][0]["sizes"][0]["adds"] = ["A page with the salon's number."]
    save(planned, held)
    make_sheet(planned)
    assert read_sheet(planned)["work"] != first


def test_a_title_without_plain_letters_still_gets_an_id(
    planned: Path, held: dict[str, Any]
) -> None:
    """The builder allows only small letters, digits and hyphens."""
    for title, name in (("\u7f8e\u5bb9", "app"), ("-A" * 60, "a" + "-a" * 24)):
        save(planned, held | {"title": title})
        make_sheet(planned)
        assert read_sheet(planned)["id"] == f"{name}-scope"


def test_a_page_that_is_behind_stops_it(
    planned: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """People size what they can read, so the page has to say the same."""
    held["features"][0]["name"] = "Something new"
    (planned / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")
    assert make_sheet(planned) == 1

    (planned / "docs/goblin/SPEC.md").unlink()
    assert make_sheet(planned) == 1

    assert capsys.readouterr().err.count('Run "write" first') == 1 + 1
    assert not (planned.parent / "sheet.json").exists()


def test_an_answer_without_a_feature_stops_it(
    planned: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The person can only size what's in the spec."""
    held["features"][0]["carries_out"].remove("A2")
    save(planned, held)

    assert make_sheet(planned) == 1
    assert "No feature carries out A2. " in capsys.readouterr().err
    assert not (planned.parent / "sheet.json").exists()


@pytest.mark.parametrize(
    "name", ["salon/docs/goblin/spec.json", "salon/sheet.json", "other/../salon/x"]
)
def test_the_sheet_never_lands_in_the_apps_folder(
    planned: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """It could replace the spec's own data."""
    kept = {path: path.read_bytes() for path in planned.rglob("*") if path.is_file()}

    assert make_sheet(planned, name) == 1

    assert "is in the app's folder" in capsys.readouterr().err
    assert kept == {
        path: path.read_bytes() for path in planned.rglob("*") if path.is_file()
    }


def test_a_failed_write_keeps_the_last_sheet(
    planned: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full disk leaves nothing half-written."""
    make_sheet(planned)
    first = read_sheet(planned)

    def fill_the_disk(path: Path, content: bytes) -> int:
        path.touch()
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), len(content))

    monkeypatch.setattr(Path, "write_bytes", fill_the_disk)

    assert make_sheet(planned) == 1
    assert read_sheet(planned) == first
    assert {path.name for path in planned.parent.iterdir()} == {"salon", "sheet.json"}
