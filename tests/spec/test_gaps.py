"""What the attacks on a draft found is fixed or listed, and never lost."""

import json
from pathlib import Path
from typing import Any

import pytest
import spec
from goblin.spec.data import read_spec
from goblin.spec.gaps import SIDES
from goblin.spec.page import write_page
from goblin.spec.slider_export import export

from tests.spec.conftest import SKILL

NOBODY = "Nobody has looked yet for: "
OPEN = {"facts": [], "security": ["Old data\nstays <!-- on."], "newcomer": ["Odd."]}


def save(app: Path, held: dict[str, Any], gaps: object) -> None:
    """Save a spec with these gaps."""
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held | {"gaps": gaps}), encoding="utf-8")


def gaps_on(page: str) -> str:
    """Return the part of the page about gaps, or nothing."""
    _, _, after = page.partition("\n\n## Known gaps\n\n")
    return after.partition("\n\n## ")[0]


def test_what_stays_open_is_on_the_page_and_the_slider(app: Path, held: Any) -> None:
    """The person sees it before they choose a size."""
    save(app, held, OPEN)
    made = read_spec(app)

    assert gaps_on(write_page(made)) == "- Old data stays \\<!-- on.\n- Odd."
    assert export(made, "", "")["unsure"][-2:] == ["Old data stays <!-- on.", "Odd."]


def test_an_attack_that_found_nothing_leaves_no_trace(app: Path, held: Any) -> None:
    """There's nothing to tell the person."""
    save(app, held, {side: [] for side in SIDES})

    assert "Known gaps" not in write_page(read_spec(app))


def test_an_attack_that_never_ran_shows(app: Path, held: Any) -> None:
    """An empty list would say that someone looked."""
    save(app, held, {"facts": ["No price."]})

    assert gaps_on(write_page(read_spec(app))) == (
        f"- No price.\n- {NOBODY}security, what trips up a newcomer."
    )


def test_the_slider_waits_for_every_attack(
    app: Path, held: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """The page can be made before, because the attackers read it."""
    del held["gaps"]
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")
    (app / "docs/goblin/IDEA.md").write_text("An idea", encoding="utf-8")
    out = app.parent / "sheet.json"
    slider = ["slider", "--folder", str(app), "--out", str(out)]

    assert spec.main(["write", "--folder", str(app)]) == 0
    assert spec.main(slider) == 1

    said = capsys.readouterr().err
    assert f"{NOBODY}missing facts, security, what trips up a newcomer. " in said
    assert not out.exists()


@pytest.mark.parametrize(
    "gaps, problem",
    [
        ([], "Gaps has to be an object with named parts."),
        ({"speed": []}, 'Gaps has a part called "speed", and nothing reads that.'),
        ({"security": "None"}, 'Gaps needs "security" to be a list of sentences.'),
        ({"facts": [""]}, 'Gaps needs "facts" to be a list of sentences.'),
    ],
)
def test_gaps_that_are_not_whole_are_refused(
    app: Path,
    held: Any,
    capsys: pytest.CaptureFixture[str],
    gaps: object,
    problem: str,
) -> None:
    """The message names the side."""
    save(app, held, gaps)

    assert spec.main(["write", "--folder", str(app)]) == 1
    assert problem in capsys.readouterr().err


def test_the_attack_page_has_each_side_and_asks_about_leaving() -> None:
    """A plan with no way to delete an account has to be caught by reading this."""
    page = (SKILL / "references" / "attack.md").read_text(encoding="utf-8")
    parts = {part.partition("\n")[0].lower(): part for part in page.split("\n## ")}

    assert [name for name in SIDES.values() if name not in parts] == []
    assert "a way to delete an account" in parts["security"]
