"""A note gets settled, and nobody has to choose every size again for it."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import scope

from tests.scope.conftest import apply, change, data, drop_line, page

HOW = "Only the leader adds songs now."


@pytest.fixture(name="scoped")
def make_scoped_app(app: Path, brief: str, capsys: pytest.CaptureFixture[str]) -> Path:
    """Make an app whose sizes were chosen, with three notes."""
    assert apply(app, brief) == 0
    capsys.readouterr()
    return app


def settle(app: Path, *more: str, how: str = HOW) -> int:
    """Say what was done about a note."""
    return scope.main(["settle", "--folder", str(app), "--how", how, *more])


def edit(app: Path, alter: Callable[[Any], None]) -> None:
    """Change the spec's data, by the ID of each feature."""
    held = data(app, "spec.json")
    alter({each["id"]: each for each in held["features"]})
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")


def add_to_songs(features: Any) -> None:
    """Put what the note asks for into the size they chose."""
    features["songs"]["sizes"][1]["adds"].append("Nobody else can add a song.")
    features["songs"]["sizes"][1]["issues"] = 5


def test_a_note_that_changed_a_size_keeps_every_choice(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The plan holds what they asked for, and the note says what came of it."""
    before = data(scoped, "scope.json")["features"]
    edit(scoped, add_to_songs)

    assert settle(scoped, "--feature", "songs") == 0

    after = data(scoped, "scope.json")["features"]
    assert [each["size"] for each in after] == [each["size"] for each in before]
    assert "- Nobody else can add a song.\n" in page(scoped, "SPEC.md")
    assert f"not me **Settled:** {HOW}\n" in page(scoped, "SCOPE.md")
    assert "| The song list | Lean, changed since | 5 |" in page(scoped, "SCOPE.md")
    assert 'Where it says "changed since", ' in page(scoped, "SCOPE.md")
    said = capsys.readouterr().out
    assert (
        "in each one when you ask for the yes:\n- The song list (songs): Lean\n" in said
    )
    assert "about 9 pieces of work" in said
    assert "- Printing: My favorite | really\n" in said
    assert "Only the leader, please." not in said


def test_a_changed_size_stays_marked_until_they_choose_again(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Settling another note doesn't make it one they saw."""
    edit(scoped, add_to_songs)
    settle(scoped, "--feature", "songs")

    settle(scoped, "--feature", "print")
    assert "Lean, changed since" in page(scoped, "SCOPE.md")

    capsys.readouterr()
    assert change(scoped, "songs", "Lean") == 0
    assert "changed since" not in page(scoped, "SCOPE.md")
    assert "changed after they chose" not in capsys.readouterr().out


def test_a_changed_id_that_no_feature_has_is_named(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A typo would look like a spec that doesn't fit."""
    edit(scoped, add_to_songs)

    assert settle(scoped, "--changed", "songz") == 1
    assert "No feature is called songz. There are: songs, " in capsys.readouterr().err


def test_the_note_below_the_sliders_can_change_several_features(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each one that changed is named, so no other change slips by."""
    edit(scoped, add_to_songs)
    spec_before = page(scoped, "SPEC.md")

    assert settle(scoped) == 1
    assert "doesn't fit the spec as it is now" in capsys.readouterr().err
    assert page(scoped, "SPEC.md") == spec_before

    assert settle(scoped, "--changed", "songs") == 0
    assert f"\n\n**Settled:** {HOW}\n\n" in page(scoped, "SCOPE.md")
    assert "We sing on Tuesdays" not in capsys.readouterr().out


def test_a_note_can_be_settled_with_no_change(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Once all of them are, nothing is left to read out."""
    assert settle(scoped) == 0
    assert settle(scoped, "--feature", "songs") == 0
    capsys.readouterr()

    assert settle(scoped, "--feature", "print") == 0
    assert "nobody settled" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("more", "reason"),
    [
        (["--feature", "sign-in"], "They wrote nothing beside Signing in, so"),
        (["--feature", "gone"], "No feature is called gone. There are: songs, "),
    ],
)
def test_there_has_to_be_a_note(
    scoped: Path, more: list[str], reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """An answer to nothing would look like something they asked for."""
    assert settle(scoped, *more) == 1
    assert reason in capsys.readouterr().err


def test_what_was_done_is_one_line_of_words(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A second line would leave the list on the page."""
    assert settle(scoped, "--feature", "songs", how=" \n ") == 1
    assert "Say what was done" in capsys.readouterr().err

    assert settle(scoped, "--feature", "songs", how="Done.\n## More") == 0
    assert "**Settled:** Done. ## More\n" in page(scoped, "SCOPE.md")


def test_with_no_note_below_there_is_nothing_to_settle(
    app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The brief leaves that part out when it's empty."""
    words = drop_line(brief)
    start, end = words.index("## Reviewer notes"), words.index("## The scale")
    assert apply(app, words[:start] + words[end:]) == 0

    assert settle(app) == 1
    assert "They wrote nothing below the sliders" in capsys.readouterr().err


def add_features(app: Path, *names: str) -> None:
    """Put new features in the spec, each like the printing one."""
    held = data(app, "spec.json")
    held["features"] += [
        held["features"][3] | {"id": name.lower(), "name": name} for name in names
    ]
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")


def test_a_new_feature_gets_its_size_in_the_chat(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody has to move every slider again for one line in a note."""
    before = data(scoped, "scope.json")["features"]
    add_features(scoped, "Tuner")

    assert settle(scoped, "--feature", "songs") == 1
    said = capsys.readouterr().err
    assert "The sizes they chose are safe in it." in said
    assert "- These are new, so nobody chose a size: Tuner (tuner). Show " in said
    assert "--changed" not in said

    assert change(scoped, "tuner", "Lean") == 0

    *kept, added = data(scoped, "scope.json")["features"]
    assert kept == before
    assert (added["id"], added["size"], added["chosen"]) == ("tuner", "Lean", True)
    assert "| Tuner | Lean |" in page(scoped, "SCOPE.md")
    assert settle(scoped, "--feature", "songs") == 0


def test_two_new_features_get_their_sizes_together(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One at a time would leave the other without a choice, and that's refused."""
    add_features(scoped, "Tuner", "Metronome")
    assert change(scoped, "tuner", "Lean") == 1
    assert "nobody chose a size: Metronome (metronome). " in capsys.readouterr().err
    command = ["change", "--folder", str(scoped), "--feature", "tuner", "--size"]

    assert scope.main([*command, "Lean", "--feature", "metronome"]) == 1
    assert "Give each --feature one --size" in capsys.readouterr().err

    more = ["Lean", "--feature", "metronome", "--size", "Solid"]
    assert scope.main([*command, *more]) == 0
    sizes = {
        each["id"]: each["size"] for each in data(scoped, "scope.json")["features"]
    }
    assert (sizes["tuner"], sizes["metronome"]) == ("Lean", "Solid")


def test_a_refusal_says_which_sizes_changed_and_what_to_run(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otherwise it reads as if every choice was lost."""
    edit(scoped, add_to_songs)

    assert change(scoped, "practice", "Lean") == 1

    said = capsys.readouterr().err
    assert "- The sizes of these changed: The song list (songs). " in said
    assert "scope.py settle or change with --changed songs. Every" in said
    changing = ["change", "--folder", str(scoped), "--feature", "practice"]
    assert scope.main([*changing, "--size", "Lean", "--changed", "songs"]) == 0
    assert "- The song list (songs): Lean\n" in capsys.readouterr().out


def test_a_feature_that_left_the_spec_is_named(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They chose it, so it doesn't go without a word."""
    held = data(scoped, "spec.json")
    del held["features"][3]
    path = scoped / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")

    assert settle(scoped) == 1
    assert "doesn't have them anymore: print. Put them back." in capsys.readouterr().err


def test_a_plan_links_only_to_pages_that_are_there(scoped: Path) -> None:
    """No feature here carries out a decision, so there may be no page of them."""
    assert "DECISIONS.md" not in page(scoped, "SPEC.md")
    assert "It builds on [the idea](IDEA.md) and [the scope](SCOPE.md). What" in page(
        scoped, "SPEC.md"
    )
