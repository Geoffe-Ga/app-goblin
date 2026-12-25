"""Every kind of app has one pack, one label, and limits that come up first."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import packs
import pytest

Show = Callable[[object], str]
GOOD: dict[str, Any] = {
    "name": "Robot",
    "covers": "Things that move.",
    "label": "proven",
    "proof": "https://robot.example/live",
    "languages": [{"name": "C", "job": "Moves it.", "checks": {"Tests": "by hand"}}],
    "hosting": ["In the shed."],
    "skeleton": "first.md",
    "limits": ["It can't climb stairs."],
}
PLANNED = {
    key: value
    for key, value in GOOD.items()
    if key not in {"languages", "hosting", "skeleton", "proof"}
} | {"label": "not yet"}
BUILD = """
## Languages and checks
C. Moves it.
- Tests: by hand

## Hosting
- In the shed.

## First skeleton
Read {skeleton}
"""
PROVEN = """\
# Robot: proven
Things that move.

This one went live: https://robot.example/live

## Known limits
- It can't climb stairs.
"""
UNPROVEN = """\
# Robot: {label}
Things that move.

## Say this before they choose it
- {warning}
- It can't climb stairs.

Then ask whether to go on. Planning works for every kind.
"""


def write_pack(folder: Path, kind: str, held: object) -> Path:
    """Write a pack with its skeleton, and return its folder."""
    home = folder / kind
    home.mkdir()
    (home / "pack.json").write_text(json.dumps(held), encoding="utf-8")
    (home / "first.md").write_text("# First", encoding="utf-8")
    return home


@pytest.fixture(name="shown")
def show_a_kind(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Show:
    """Return a way to write a pack and read what the script says about it."""

    def show(held: object) -> str:
        write_pack(tmp_path, "robot", held)
        assert packs.main(["show", "robot"], tmp_path) == 0
        return capsys.readouterr().out.replace(str(tmp_path), "PACKS")

    return show


@pytest.mark.parametrize("kind", packs.kinds())
def test_every_file_a_pack_names_exists(kind: str) -> None:
    """A pack that points nowhere would stop a build halfway."""
    build = packs.load(kind).build
    pages = [build.skeleton] if build else []

    for page in pages:
        text = page.read_text(encoding="utf-8")
        links = re.findall(r"\]\(([^)]+)\)", text)
        assert text.startswith("# ")
        assert [link for link in links if not (page.parent / link).is_file()] == []


def test_the_web_pack_covers_python_and_typescript() -> None:
    """Web apps in these two languages come first."""
    build = packs.load("web-app").build

    assert build
    assert [each.name for each in build.languages] == ["Python", "TypeScript"]
    assert all({"Types", "Tests"} <= {*each.checks} for each in build.languages)


@pytest.mark.parametrize("kind", ["iphone-app", "apple-watch-app", "mac-app"])
def test_apple_apps_say_why_they_cannot_be_built_here(
    capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """Finding out halfway would waste the person's plan."""
    assert packs.main(["show", kind]) == 0

    said = capsys.readouterr().out.partition("## Say this before they choose it")[2]
    assert "It can't be built in Duet's workspace, which runs on Linux." in said
    assert "Planning works for every kind." in said
    assert "## Languages" not in said


def test_a_proven_kind_shows_the_app_that_went_live(shown: Show) -> None:
    """The limits still come before how it's built."""
    assert shown(GOOD) == PROVEN + BUILD.format(skeleton="PACKS/robot/first.md")


def test_an_experimental_kind_brings_up_its_limits_first(shown: Show) -> None:
    """The person hears them before they choose."""
    warning = "No app of this kind has gone from idea to live with App Goblin yet."

    said = shown(GOOD | {"label": "experimental"})

    assert said == UNPROVEN.format(label="experimental", warning=warning) + (
        BUILD.format(skeleton="PACKS/robot/first.md")
    )


def test_a_kind_that_cannot_be_built_can_still_be_planned(shown: Show) -> None:
    """A pack without a build is whole when its label says so."""
    warning = "App Goblin can plan this kind of app, and can't build it yet."

    assert shown(PLANNED) == UNPROVEN.format(label="not yet", warning=warning)


@pytest.mark.parametrize("kind", ["game", "../packs/robot", ""])
def test_a_kind_without_a_pack_is_not_yet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """It names the packs there are, because the name may only be a near miss."""
    write_pack(tmp_path, "robot", GOOD)

    assert packs.main(["show", kind], tmp_path) == 0

    said = capsys.readouterr().out
    assert said.startswith(f"# {kind!r}: not yet\n")
    assert "These have one: robot.\n" in said
    assert "can't build it yet" in said
    assert "Planning works for every kind." in said


def test_list_prints_each_kind_once_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder without a pack in it isn't a kind."""
    write_pack(tmp_path, "robot", GOOD)
    write_pack(tmp_path, "drone", PLANNED)
    (tmp_path / "empty").mkdir()

    assert packs.main(["list"], tmp_path) == 0
    assert capsys.readouterr().out == (
        "drone (not yet): Things that move.\nrobot (proven): Things that move.\n"
    )


@pytest.mark.parametrize("key", sorted(GOOD))
@pytest.mark.parametrize("value", [None, "", [], 7])
def test_a_gap_is_never_shown_as_a_whole_pack(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], key: str, value: object
) -> None:
    """A pack with no limits would read as an app with no limits."""
    write_pack(tmp_path, "robot", GOOD | {key: value})

    assert packs.main(["show", "robot"], tmp_path) == 1
    assert capsys.readouterr() == (
        "",
        f"The robot pack is damaged: it has no {key}. "
        "Remove the plugin and add it again.\n",
    )


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        ({"limits": ["One.", ""]}, "not every line of its limits is words"),
        ({"hosting": ["One.", 2]}, "not every line of its hosting is words"),
        ({"languages": ["C"]}, "it has no checks"),
        ({"skeleton": "gone.md"}, "gone.md isn't there"),
        ({"label": "Proven"}, "'Proven' isn't a label"),
        ({"proof": "It works, trust me."}, "its proof isn't a link"),
        ({"proof": "http://robot.example/live"}, "its proof isn't a link"),
        ({"proof": "https://robot"}, "its proof isn't a link"),
    ],
)
def test_a_damaged_part_is_named(
    tmp_path: Path, changed: dict[str, object], reason: str
) -> None:
    """The reason says what to look at."""
    write_pack(tmp_path, "robot", GOOD | changed)

    with pytest.raises(packs.PackError, match=re.escape(reason)):
        packs.load("robot", tmp_path)


@pytest.mark.parametrize("held", [b"", b"[]", b"{", b"\xff"])
def test_a_file_that_is_not_a_pack_is_refused(tmp_path: Path, held: bytes) -> None:
    """One damaged pack can't pass as an empty one."""
    (write_pack(tmp_path, "robot", GOOD) / "pack.json").write_bytes(held)

    with pytest.raises(packs.PackError, match="The robot pack is damaged"):
        packs.load("robot", tmp_path)
