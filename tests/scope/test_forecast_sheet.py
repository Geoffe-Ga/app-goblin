"""The slider's page shows the forecast, from the same numbers as the chat."""

import json
import subprocess  # nosec B404 - runs the plugin's own builder on a sheet made here
import sys
from pathlib import Path
from typing import Any

import forecast
import pytest
from goblin.scope.costs import NOT_IN_IT
from goblin.scope.forecast_page import Basis
from goblin.scope.forecast_sheet import add_forecast
from goblin.spec.data import SpecError, read_spec
from goblin.spec.slider_export import export

from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub
from tests.scope import finished
from tests.scope.finished import TOOK, put_history
from tests.scope.test_costs import PACE, PRICES, needs, without_a_server
from tests.status.apps import HOME

__all__ = ["fake_github", "key"]

BUILDER = Path(__file__).parents[2] / "plugin/skills/scope-slider/scripts/build.py"


@pytest.fixture(name="sheet")
def make_sheet(app: Path) -> Path:
    """Make the slider's input for an app whose second song list needs a database."""
    path = app.parent / "sheet.json"
    held = export(needs(app, 0, 1), "An app for the choir.")
    path.write_text(json.dumps(held), encoding="utf-8")
    return path


def read(sheet: Path) -> Any:
    """Return what the slider gets."""
    return json.loads(sheet.read_text(encoding="utf-8"))


def used(sheet: Path) -> list[Any]:
    """Return what each size of the song list uses."""
    return [level.get("uses") for level in read(sheet)["features"][0]["levels"]]


def build(sheet: Path) -> str:
    """Build the page with the bundled skill, which refuses a sheet it can't read."""
    command = [sys.executable, "-I", str(BUILDER), str(sheet)]
    subprocess.run(command, check=True, capture_output=True)  # nosec B603
    return sheet.with_suffix(".html").read_text(encoding="utf-8")


def test_the_page_gets_the_pace_and_the_prices(app: Path, sheet: Path) -> None:
    """Everything else in the sheet stays as it was."""
    before = read(sheet)
    add_forecast(sheet, read_spec(app), Basis(PACE, 5, PRICES))

    after = read(sheet)
    assert after["forecast"] == {
        "basis": [PACE.say_basis(), NOT_IN_IT],
        "days": {"low": 0.5, "high": 1},
        "monthly": [
            {
                "id": "railway",
                "name": "Hosting",
                "low": 5,
                "high": 10,
                "why": "The plan is $5. Read at https://a.example.",
                "always": True,
            },
            {
                "id": "database",
                "name": "A database",
                "low": 0,
                "high": 4,
                "why": "It stays on. Read at https://b.example.",
            },
        ],
    }
    assert used(sheet) == [None, ["database"], None, None, None]
    del after["forecast"], after["features"][0]["levels"][1]["uses"]
    assert after == before
    assert "What the forecast rests on" in build(sheet)


def test_without_numbers_the_page_says_why(app: Path, sheet: Path) -> None:
    """An older forecast in the sheet goes, with what the sizes used in it."""
    add_forecast(sheet, read_spec(app), Basis(PACE, 5, PRICES))
    add_forecast(sheet, read_spec(app), Basis(None, 1, None, "Old prices."))

    few, prices = read(sheet)["forecast"]["basis"]
    assert "So far: 1." in few
    assert prices == "Old prices."
    assert [*read(sheet)["forecast"]] == ["basis"]
    assert used(sheet) == [None] * 5
    build(sheet)


def test_a_sheet_from_an_older_spec_gets_no_forecast(app: Path, sheet: Path) -> None:
    """Its sizes may mean something else."""
    held = json.loads((app / "docs/goblin/spec.json").read_text(encoding="utf-8"))
    held["features"][0]["sizes"][4]["issues"] += 1
    (app / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")
    before = sheet.read_bytes()

    with pytest.raises(SpecError, match="isn't made from the spec as it is now"):
        add_forecast(sheet, read_spec(app), Basis(PACE, 5, PRICES))
    assert sheet.read_bytes() == before


@pytest.mark.parametrize("text", ["{", "[]", "{}", '{"work": 1}'])
def test_any_other_file_is_left_alone(app: Path, sheet: Path, text: str) -> None:
    """The name of a file is easy to mix up."""
    sheet.write_text(text, encoding="utf-8")

    with pytest.raises(SpecError, match="isn't a sheet for the scope slider"):
        add_forecast(sheet, read_spec(app), Basis(PACE, 5, PRICES))
    assert sheet.read_text(encoding="utf-8") == text


def test_the_script_adds_it(
    fake: FakeGitHub,
    _key: None,
    app: Path,
    sheet: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """It reads the history itself, and says so when it can't."""
    finished.finish_an_epic(fake)
    lines = [json.dumps(TOOK | {"epic": epic}) for epic in range(1, 4)]
    put_history(fake, "\n".join(lines))
    command = ["add", "--folder", str(app), "--sheet", str(sheet)]
    capsys.readouterr()

    assert forecast.main(command, api=fake.url) == 0
    assert read(sheet)["forecast"]["days"] == {"low": 0.75, "high": 0.75}
    assert capsys.readouterr().out == (
        f"Added to {sheet}. Give it to the scope slider's build.py.\n"
    )

    del fake.answers["GET", HOME]
    assert forecast.main(command, api=fake.url) == 0
    assert "days" not in read(sheet)["forecast"]
    assert "Can't reach o/app-goblin-apps" in capsys.readouterr().out


def test_the_page_counts_a_server_only_where_its_needed(app: Path) -> None:
    """An app without one shows no price until a slider brings it in."""
    without_a_server(app)
    spec = needs(app, 0, 2)
    sheet = app.parent / "sheet.json"
    sheet.write_text(json.dumps(export(spec, "An app for the choir.")))

    add_forecast(sheet, spec, Basis(None, 0, PRICES))

    monthly = read(sheet)["forecast"]["monthly"]
    assert not [each for each in monthly if "always" in each]
    assert used(sheet) == [None, None, ["railway", "database"], None, None]
    assert "Choir Songbook" in build(sheet)
