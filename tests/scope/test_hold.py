"""Something can be in the plan, and wait there until the person says so."""

import json
from pathlib import Path

import pytest
import scope

from tests.scope.conftest import apply, change, data, page

UNTIL = "Until you say that the choir has tried it."


@pytest.fixture(name="scoped")
def make_scoped_app(app: Path, brief: str, capsys: pytest.CaptureFixture[str]) -> Path:
    """Make an app whose sizes were chosen, with nothing on hold."""
    assert apply(app, brief) == 0
    assert "wait" not in capsys.readouterr().out + page(app, "SCOPE.md")
    return app


def hold(app: Path, feature: str, until: str = UNTIL) -> int:
    """Keep a feature back."""
    command = ["hold", "--folder", str(app), "--feature", feature, "--until", until]
    return scope.main(command)


def go(app: Path, feature: str) -> int:
    """Let it start after all."""
    return scope.main(["go", "--folder", str(app), "--feature", feature])


def test_a_hold_is_on_both_pages_and_in_the_message(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The yes to the scope is about the waiting too."""
    before = data(scoped, "scope.json")["features"]

    assert hold(scoped, "print") == 0

    line = f"- Printing (print): {UNTIL}\n"
    assert (
        f"get no issue before it. Say so when you ask for the yes:\n{line}"
        in capsys.readouterr().out
    )
    for name in ("SPEC.md", "SCOPE.md"):
        assert "## What waits for your word\n\nThese are in " in page(scoped, name)
        assert "They come to about 3 pieces of work. No issue" in page(scoped, name)
        assert line in page(scoped, name)
    assert "| Printing | Bloated, App Goblin's pick, on hold | 3 |" in page(
        scoped, "SCOPE.md"
    )
    assert f"\n\n**On hold:** {UNTIL}\n\n" in page(scoped, "SPEC.md")
    after = data(scoped, "scope.json")["features"]
    assert after == [*before[:3], before[3] | {"waits": UNTIL}]


def test_their_word_lifts_it_and_the_scope_needs_a_new_yes(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The pages are the ones from before the hold again."""
    before = page(scoped, "SCOPE.md"), page(scoped, "SPEC.md")
    hold(scoped, "print")
    capsys.readouterr()

    assert go(scoped, "print") == 0

    said = capsys.readouterr().out
    assert "get a new yes to the scope. Then add the issues for it" in said
    assert "wait for their word" not in said
    assert (page(scoped, "SCOPE.md"), page(scoped, "SPEC.md")) == before


def test_a_new_brief_or_size_keeps_the_hold(
    scoped: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The sliders don't show it, so moving them can't have meant to lift it."""
    hold(scoped, "print")
    change(scoped, "print", "Lean")
    assert "| Printing | Lean, on hold |" in page(scoped, "SCOPE.md")
    capsys.readouterr()

    assert apply(scoped, brief) == 0

    assert f"- Printing (print): {UNTIL}\n" in capsys.readouterr().out
    assert data(scoped, "scope.json")["features"][3]["waits"] == UNTIL


@pytest.mark.parametrize("held", ["{", "[]", '{"features": [1]}'])
def test_a_damaged_file_does_not_stop_a_new_brief(
    scoped: Path, brief: str, held: str
) -> None:
    """The new choices replace it, as they did before there were holds."""
    (scoped / "docs/goblin/scope.json").write_text(held, encoding="utf-8")

    assert apply(scoped, brief) == 0
    assert data(scoped, "scope.json")["features"][0]["waits"] == ""


def test_what_needs_something_on_hold_is_named(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It would be built without the thing that makes it safe."""
    change(scoped, "sign-in", "Solid")
    change(scoped, "practice", "Solid")
    capsys.readouterr()

    assert hold(scoped, "sign-in") == 0

    warned = (
        "- Practice recordings: one for each voice needs Signing in, which is on hold. "
        "A recording has a singer's voice on it, and a shared password spreads.\n"
    )
    assert f"Ask whether both should wait:\n{warned}" in capsys.readouterr().out
    assert warned in page(scoped, "SCOPE.md")

    assert hold(scoped, "practice") == 0
    assert "both should wait" not in capsys.readouterr().out


def test_what_leaves_the_plan_stops_waiting(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """There's nothing to wait for then. Bringing it back brings the hold back."""
    change(scoped, "practice", "Lean")
    hold(scoped, "practice")
    capsys.readouterr()

    change(scoped, "practice", "Skeletal")
    assert "wait for their word" not in capsys.readouterr().out
    assert "on hold" not in page(scoped, "SCOPE.md")

    change(scoped, "practice", "Lean")
    assert "wait for their word" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("feature", "until", "reason"),
    [
        ("gone", UNTIL, "No feature is called gone. There are: songs, "),
        ("print", " \n ", "Say what it waits for, in their words"),
        ("practice", UNTIL, "for each voice isn't in this version, so there's nothing"),
    ],
)
def test_a_hold_needs_a_feature_and_a_reason(
    scoped: Path,
    capsys: pytest.CaptureFixture[str],
    feature: str,
    until: str,
    reason: str,
) -> None:
    """Nothing is saved without them."""
    change(scoped, "practice", "Skeletal")
    before = page(scoped, "scope.json")

    assert hold(scoped, feature, until) == 1

    assert reason in capsys.readouterr().err
    assert page(scoped, "scope.json") == before


def test_only_what_waits_can_start(
    scoped: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A yes to something that was never held is a sign of a wrong ID."""
    assert go(scoped, "songs") == 1
    assert "The song list isn't on hold." in capsys.readouterr().err


def test_choices_from_before_there_were_holds_still_count(scoped: Path) -> None:
    """An older version of the plugin saved them without that part."""
    held = data(scoped, "scope.json")
    for each in held["features"]:
        del each["waits"]
    path = scoped / "docs/goblin/scope.json"
    path.write_text(json.dumps(held), encoding="utf-8")

    assert change(scoped, "songs", "Solid") == 0
