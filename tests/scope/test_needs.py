"""A cut that breaks something they keep brings up a warning, with both ways out."""

import json
from pathlib import Path
from typing import Any

import pytest
from goblin.spec.data import read_spec

from tests.scope.conftest import apply, change, data, drop_line, page

BROKEN = (
    "Practice recordings: one for each voice at Solid needs Signing in at Solid or "
    "higher, and that's at Lean. A recording has a singer's voice on it, and a shared "
    "password spreads. Set Signing in (sign-in) to Solid, or Practice recordings: one "
    "for each voice (practice) to Lean."
)
SONGS = {
    "id": "songs",
    "size": "Lean",
    "chosen": True,
    "note": "",
    "settled": "",
    "version": "0",
}


@pytest.fixture(name="scoped")
def make_scoped_app(app: Path, brief: str, capsys: pytest.CaptureFixture[str]) -> Path:
    """Make an app whose sizes were chosen, with nothing broken yet."""
    assert apply(app, brief) == 0
    assert "break" not in capsys.readouterr().out + page(app, "SCOPE.md")
    return app


def sizes(app: Path) -> dict[str, str]:
    """Return the size of each feature."""
    return {each["id"]: each["size"] for each in data(app, "scope.json")["features"]}


def test_a_cut_that_breaks_something_kept_is_said_twice(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """In the chat now, and on the page that they say yes to."""
    assert change(scoped, "practice", "Solid") == 0

    said = capsys.readouterr().out
    assert "The plan is about 11 pieces of work, " in said
    assert (
        "These sizes break something they keep. Ask which way out they want, and set "
        f"it with the change command:\n- {BROKEN}\n"
    ) in said
    assert f"## What these sizes break\n\n- {BROKEN}\n\n" in page(scoped, "SCOPE.md")


@pytest.mark.parametrize(
    ("feature", "size"), [("sign-in", "Solid"), ("practice", "Lean")]
)
def test_either_way_out_settles_it(
    scoped: Path, capsys: pytest.CaptureFixture[str], feature: str, size: str
) -> None:
    """Bring back what's needed, or cut what needs it."""
    change(scoped, "practice", "Solid")
    capsys.readouterr()

    assert change(scoped, feature, size) == 0

    assert "break" not in capsys.readouterr().out + page(scoped, "SCOPE.md")


def test_the_barest_version_has_only_one_way_out(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Cutting it to Skeletal would stop the warning and leave the hole."""
    held = data(app, "spec.json")
    held["features"][0]["needs"] = [
        {
            "feature": "sign-in",
            "from": "Skeletal",
            "at_least": "Lean",
            "why": "Anyone could copy the music.",
        }
    ]
    (app / "docs/goblin/spec.json").write_text(json.dumps(held), encoding="utf-8")
    kept = (Path(__file__).parent / "brief.md").read_text(encoding="utf-8")
    assert apply(app, kept.replace("{version}", read_spec(app).version)) == 0
    change(app, "songs", "Skeletal")
    capsys.readouterr()

    assert change(app, "sign-in", "Skeletal") == 0

    assert (
        "The song list at Skeletal needs Signing in at Lean or higher, and that's at "
        "Skeletal. Anyone could copy the music. Set Signing in (sign-in) to Lean. No "
        "size of The song list goes without it.\n"
    ) in capsys.readouterr().out


def test_a_size_they_give_in_the_chat_is_their_choice(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Also when it's the size that the goblin had picked."""
    assert "| Printing | Bloated, App Goblin's pick |" in page(scoped, "SCOPE.md")

    change(scoped, "print", "Bloated")

    assert "| Printing | Bloated |" in page(scoped, "SCOPE.md")
    assert "- Printing (print)" not in capsys.readouterr().out
    assert data(scoped, "scope.json")["features"][3]["chosen"] is True


def test_a_change_keeps_every_other_choice_and_note(scoped: Path) -> None:
    """The plan is made again from the same choices, with one size changed."""
    before = data(scoped, "scope.json")

    change(scoped, "songs", "Solid")

    after = data(scoped, "scope.json")
    assert after["features"][0] == before["features"][0] | {"size": "Solid"}
    assert after["features"][1:] == before["features"][1:]
    assert after["note"] == before["note"]
    assert "- People search by title, composer or first line.\n" in page(
        scoped, "SPEC.md"
    )


def test_a_brief_that_carries_the_pages_warning_reads_the_same(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The warning is worked out from the spec, never taken from the paste."""
    capsys.readouterr()
    heading = "## Keep exactly as they are\n\n- Printing: Bloated ("
    top, _, kept = brief.rpartition(heading)
    warning = (
        "## Cuts that break something kept\n\n"
        "Ask the reviewer which way out to take for each of these before you change "
        "anything.\n\n"
        "- One at Lean needs two. Ways out: Set two to Lean, or Set one to Skeletal."
        "\n\n"
    )
    text = f"{top}{warning}{heading}{kept}"

    assert apply(app, text) == 0
    said = capsys.readouterr().out
    assert "isn't saved anywhere" not in said
    assert "These sizes break" not in said


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (None, "Nobody chose the sizes yet."),
        ({"features": []}, "doesn't fit the spec as it is now."),
        (
            {"features": [SONGS | {"size": "Big"}]},
            "can't be read",
        ),
        (
            {"features": [SONGS | {"id": "gone"}]},
            "spec.json doesn't have them anymore: gone.",
        ),
        ({"features": [SONGS]}, "doesn't fit the spec as it is now."),
        ({"features": 3}, "can't be read"),
    ],
)
def test_choices_that_do_not_fit_are_refused(
    scoped: Path,
    capsys: pytest.CaptureFixture[str],
    edit: dict[str, Any] | None,
    reason: str,
) -> None:
    """Anyone can edit the file, so it's checked before it's used."""
    path = scoped / "docs/goblin/scope.json"
    if edit is None:
        path.unlink()
    else:
        path.write_text(json.dumps(data(scoped, "scope.json") | edit), encoding="utf-8")
    before = page(scoped, "SPEC.md")

    assert change(scoped, "songs", "Solid") == 1

    assert reason in capsys.readouterr().err
    assert page(scoped, "SPEC.md") == before


def test_a_feature_named_twice_is_refused(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The count still fits then, and another feature is missing."""
    held = data(scoped, "scope.json")
    held["features"][1] = held["features"][0]
    path = scoped / "docs/goblin/scope.json"
    path.write_text(json.dumps(held), encoding="utf-8")

    assert change(scoped, "practice", "Solid") == 1
    assert "doesn't fit the spec as it is now." in capsys.readouterr().err


def test_an_unknown_feature_names_the_ones_there_are(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong ID changes nothing."""
    before = sizes(scoped)

    assert change(scoped, "song", "Solid") == 1

    said = capsys.readouterr().err
    assert "called song. There are: songs, sign-in, practice, print." in said
    assert sizes(scoped) == before


def test_a_line_about_an_untouched_slider_has_to_fit(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """One that names another size than the brief itself is handed back."""
    line = "- Printing: Bloated (5 of 5)\n"
    assert line in brief

    assert (
        apply(app, drop_line(brief).replace(line, "- Printing: Lean (2 of 5)\n")) == 0
    )

    assert (
        "isn't saved anywhere:\n- - Printing: Lean (2 of 5)\n"
        in capsys.readouterr().out
    )
    assert data(app, "scope.json")["features"][3]["chosen"] is True
