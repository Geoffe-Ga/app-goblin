"""Every kind of app has one pack, and nothing that a pack names is missing."""

import json
import re
from pathlib import Path
from typing import Any

import packs
import pytest

GOOD: dict[str, Any] = {
    "name": "Robot",
    "covers": "Things that move.",
    "languages": [{"name": "C", "job": "Moves it.", "checks": {"Tests": "by hand"}}],
    "hosting": ["In the shed."],
    "skeleton": "first.md",
    "limits": ["It can't climb stairs."],
}
SHOWN = """\
# Robot
Things that move.

## Known limits
- It can't climb stairs.

## Languages and checks
C. Moves it.
- Tests: by hand

## Hosting
- In the shed.

## First skeleton
Read {skeleton}
"""


def write_pack(folder: Path, kind: str, held: object) -> Path:
    """Write a pack with its skeleton, and return its folder."""
    home = folder / kind
    home.mkdir()
    (home / "pack.json").write_text(json.dumps(held), encoding="utf-8")
    (home / "first.md").write_text("# First", encoding="utf-8")
    return home


@pytest.mark.parametrize("kind", packs.kinds())
def test_every_file_a_pack_names_exists(kind: str) -> None:
    """A pack that points nowhere would stop a build halfway."""
    skeleton = packs.load(kind).skeleton
    page = skeleton.read_text(encoding="utf-8")

    links = re.findall(r"\]\(([^)]+)\)", page)
    assert page.startswith("# ")
    assert [link for link in links if not (skeleton.parent / link).is_file()] == []


def test_the_web_pack_covers_python_and_typescript() -> None:
    """Web apps in these two languages come first."""
    pack = packs.load("web-app")

    assert [language.name for language in pack.languages] == ["Python", "TypeScript"]
    assert all({"Types", "Tests"} <= {*each.checks} for each in pack.languages)


def test_show_prints_the_whole_pack_with_its_limits_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody should read about hosting before what can't be done."""
    home = write_pack(tmp_path, "robot", GOOD)

    assert packs.main(["show", "robot"], tmp_path) == 0
    assert capsys.readouterr().out == SHOWN.format(skeleton=home / "first.md")


def test_list_prints_each_kind_once_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder without a pack in it isn't a kind."""
    for kind in ("robot", "drone"):
        write_pack(tmp_path, kind, GOOD)
    (tmp_path / "empty").mkdir()

    assert packs.main(["list"], tmp_path) == 0
    assert capsys.readouterr().out == (
        "drone: Things that move.\nrobot: Things that move.\n"
    )


@pytest.mark.parametrize("kind", ["game", "../packs/robot", ""])
def test_a_kind_without_a_pack_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """The answer lists what there is, so the next try can be right."""
    write_pack(tmp_path, "robot", GOOD)

    assert packs.main(["show", kind], tmp_path) == 1
    assert capsys.readouterr().err == (
        f"There's no pack for {kind!r}. These have one: robot.\n"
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
