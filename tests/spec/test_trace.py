"""Everything the person settled has a place in the spec, and that's provable."""

import json
from pathlib import Path
from typing import Any

import pytest
import spec

from tests.spec.conftest import ANSWERS, SHEET, add_sheet

DATABASE = "2026-12-25-salon/database"


def trace(app: Path, held: dict[str, Any]) -> int:
    """Look for what a spec leaves out."""
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")
    return spec.main(["trace", "--folder", str(app)])


def test_a_spec_with_a_place_for_everything_passes(
    settled: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """A dropped answer needs no place, and one can have two."""
    held["features"][1]["carries_out"] += ["A1", DATABASE]

    assert trace(settled, held) == 0
    assert capsys.readouterr().out == (
        "Every answer (6) and decision (1) has a feature that carries it out.\n"
    )


def test_removing_a_feature_names_what_lost_its_home(
    settled: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The person's own words show what would go missing."""
    del held["features"][1], held["features"][0]["needs"]

    assert trace(settled, held) == 1
    assert capsys.readouterr().err.splitlines() == [
        f"Fix this in {settled / 'docs/goblin/spec.json'} first, in " '"carries_out":',
        "- No feature carries out A3. What it must never do: Show a customer's "
        "number to another customer.",
        "- No feature carries out A5. Where it runs: A web page. "
        "*(App Goblin's guess)*",
        f"- No feature carries out {DATABASE}. Where bookings live",
    ]


def test_a_spec_that_points_to_nothing_names_everything(
    settled: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The part can be missing, and that isn't a proof."""
    for feature in held["features"]:
        del feature["carries_out"]

    assert trace(settled, held) == 1
    assert capsys.readouterr().err.count("No feature carries out ") == 6 + 1


@pytest.mark.parametrize(
    "name, reason",
    [
        ("A9", "IDEA.md has no such answer, or it was dropped."),
        ("A7", "IDEA.md has no such answer, or it was dropped."),
        ("colors", "No sheet asks about colors."),
    ],
)
def test_a_feature_that_points_nowhere_is_named(
    settled: Path,
    held: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    name: str,
    reason: str,
) -> None:
    """A slip in an ID would look like a place."""
    held["features"][0]["carries_out"].append(name)

    assert trace(settled, held) == 1
    assert capsys.readouterr().err.splitlines()[1:] == [
        f"- Booking a visit points to {name}. {reason}"
    ]


def test_two_sheets_with_the_same_question_are_told_apart(
    settled: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The short name could mean either one."""
    add_sheet(settled, SHEET | {"id": "later"})

    assert trace(settled, held) == 1
    said = capsys.readouterr().err
    assert f"points to database. Say which one: {DATABASE}, later/database." in said

    held["features"][1]["carries_out"][-1:] = [DATABASE, "later/database"]
    assert trace(settled, held) == 0


def test_a_later_part_of_the_idea_holds_no_answers(
    settled: Path, held: dict[str, Any]
) -> None:
    """Answers can wait for a yes, and their lines can end the Windows way."""
    later = "\n## December 26, 2026\n\n- **A8. Colors:** Blue.\n"
    answers = ANSWERS.replace("## Interview answers", "## Interview answers, waiting")
    waiting = answers.replace("waiting", "waiting for a yes") + later
    (settled / "docs/goblin/IDEA.md").write_bytes(
        waiting.replace("\n", "\r\n").encode()
    )

    assert trace(settled, held) == 0


@pytest.mark.parametrize("idea", [None, "# The idea\n\n## Interview\n\n- Blue.\n"])
def test_answers_without_an_id_prove_nothing(
    settled: Path,
    held: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    idea: str | None,
) -> None:
    """Nobody can tell whether the spec has them all."""
    path = settled / "docs/goblin/IDEA.md"
    path.unlink()
    if idea:
        path.write_text(idea, encoding="utf-8")

    assert trace(settled, held) == 1
    assert "has no interview answers with an ID" in capsys.readouterr().err


def test_a_damaged_sheet_is_explained(
    settled: Path, held: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    """The person reads a line, never a traceback."""
    (settled / "docs/goblin/decisions/broken.json").write_text("{", encoding="utf-8")

    assert trace(settled, held) == 1
    assert "broken.json can't be read as a sheet" in capsys.readouterr().err
