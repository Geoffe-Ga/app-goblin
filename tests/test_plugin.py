"""The plugin loads, and every version number agrees."""

import json
import re
import subprocess  # nosec B404 - runs this repo's own script
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
import show_version

import app_goblin

ROOT = Path(__file__).parent.parent
PLUGIN = ROOT / "plugin"
# The owner's words. Only the owner changes them.
WHAT_PEOPLE_MAY_DO = (
    "You may install and use App Goblin for free. All other rights are reserved."
)


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object from a file."""
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def make_plugin(root: Path, manifest: str) -> Path:
    """Write a plugin folder that holds only this manifest."""
    folder = root / ".claude-plugin"
    folder.mkdir()
    (folder / "plugin.json").write_text(manifest, encoding="utf-8")
    return root


def test_every_place_names_the_same_license() -> None:
    """Somebody who reads one of them isn't told something else by another."""
    given = read_json(PLUGIN / ".claude-plugin" / "plugin.json")["license"]
    package = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    words = given.removeprefix("LicenseRef-").replace("-", " ").lower()

    assert package["project"]["license"] == given
    assert not [name for name in package["project"]["classifiers"] if "License" in name]
    assert words == "all rights reserved"
    for name in ("LICENSE", "README.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert words in text.lower(), name
        assert WHAT_PEOPLE_MAY_DO in text, name


def test_marketplace_points_at_the_plugin() -> None:
    """Adding this repo as a marketplace finds the plugin in it."""
    marketplace = read_json(ROOT / ".claude-plugin" / "marketplace.json")

    (entry,) = marketplace["plugins"]
    manifest = read_json(ROOT / entry["source"] / ".claude-plugin" / "plugin.json")

    assert entry["name"] == manifest["name"] == "app-goblin"
    # The manifest's version wins, so a second one here could only go stale.
    assert "version" not in entry


def test_plugin_and_package_share_one_version() -> None:
    """A release can't raise one version and forget the other."""
    manifest = read_json(PLUGIN / ".claude-plugin" / "plugin.json")

    assert manifest["version"] == app_goblin.__version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"])


def test_plugin_has_no_top_level_bin() -> None:
    """claude.ai refuses to install a plugin that has a bin folder."""
    assert not (PLUGIN / "bin").exists()


@pytest.mark.parametrize("skill", sorted((PLUGIN / "skills").glob("*/SKILL.md")))
def test_scripts_named_in_a_skill_exist(skill: Path) -> None:
    """A skill never sends Claude to a script that isn't shipped."""
    named = re.findall(
        r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", skill.read_text(encoding="utf-8")
    )

    assert [path for path in named if not (PLUGIN / path).is_file()] == []


def test_script_prints_the_version_from_any_folder(tmp_path: Path) -> None:
    """Skills run it from the person's project, not from the plugin."""
    result = subprocess.run(  # nosec B603 - fixed command, no outside input
        [sys.executable, str(PLUGIN / "scripts" / "show_version.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout == f"App Goblin {app_goblin.__version__}\n"


def test_main_prints_the_version_and_succeeds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The printed version is the manifest's."""
    exit_code = show_version.main(make_plugin(tmp_path, '{"version": "9.8.7"}'))

    assert exit_code == 0
    assert capsys.readouterr().out == "App Goblin 9.8.7\n"


@pytest.mark.parametrize(
    "manifest",
    ["not json", "[]", "{}", '{"version": ""}', '{"version": 1}', '{"version": "9"}'],
)
def test_main_explains_a_damaged_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], manifest: str
) -> None:
    """A broken install says what to do instead of printing a traceback."""
    exit_code = show_version.main(make_plugin(tmp_path, manifest))

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert captured.err == (
        "App Goblin can't read its own version. "
        "Remove the plugin and add it again.\n"
    )


def test_main_explains_a_missing_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A manifest that isn't there gets the same advice."""
    assert show_version.main(tmp_path) == 1
    assert "add it again" in capsys.readouterr().err
