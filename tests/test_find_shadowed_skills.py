"""An older skill with the same name is found, and nothing else is."""

import io
from pathlib import Path

import find_shadowed_skills
import pytest

GUIDE = Path(__file__).parent.parent / "docs" / "old-skills.md"


@pytest.fixture(name="plugin")
def make_plugin(tmp_path: Path) -> Path:
    """Make a plugin with two skills and a folder that isn't one."""
    for name in ("testing", "file-naming-conventions"):
        (tmp_path / "skills" / name).mkdir(parents=True)
        (tmp_path / "skills" / name / "SKILL.md").write_text("x", encoding="utf-8")
    (tmp_path / "skills" / "notes").mkdir()
    return tmp_path


@pytest.mark.parametrize(
    "visible, clashes",
    [
        (["testing"], ["testing"]),
        (["/testing"], ["testing"]),
        (["anthropic-skills:testing"], ["anthropic-skills:testing"]),
        (["other-plugin:testing", "testing"], ["other-plugin:testing", "testing"]),
        (["testing", " testing\n"], ["testing"]),
        (["app-goblin:testing"], []),
        (["mutation-testing", "testing-kit", "notes", "", "docs"], []),
    ],
)
def test_names_each_clash_once_with_where_it_comes_from(
    plugin: Path, visible: list[str], clashes: list[str]
) -> None:
    """The plugin's own skills and names that only look alike don't count."""
    bundled = find_shadowed_skills.bundled_names(plugin)

    assert find_shadowed_skills.find_shadowed(visible, bundled) == clashes


def test_prints_the_clashes_and_the_guide(
    plugin: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person gets the names and the way to turn them off."""
    names = ["anthropic-skills:testing", "xlsx", "file-naming-conventions"]

    assert find_shadowed_skills.main(names, plugin) == 0
    assert capsys.readouterr().out == (
        "These share a name with one of App Goblin's skills:\n"
        "- anthropic-skills:testing\n"
        "- file-naming-conventions\n"
        f"How to turn off an older copy: {find_shadowed_skills.GUIDE}\n"
    )


def test_reads_a_long_list_from_standard_input(
    plugin: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A session can see hundreds of skills, too many for one command."""
    monkeypatch.setattr("sys.argv", ["find_shadowed_skills.py"])
    monkeypatch.setattr("sys.stdin", io.StringIO("docs\ntesting\n"))

    assert find_shadowed_skills.main(plugin_root=plugin) == 0
    assert "- testing\n" in capsys.readouterr().out


def test_says_so_when_nothing_clashes(
    plugin: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No news is told in one line."""
    assert find_shadowed_skills.main(["docs"], plugin) == 0
    assert capsys.readouterr().out == (
        "No other skill shares a name with one of App Goblin's.\n"
    )


def test_the_guide_it_links_to_is_in_the_repo() -> None:
    """The link goes to a page that exists."""
    assert GUIDE.is_file()
    assert find_shadowed_skills.GUIDE.endswith("/docs/old-skills.md")
