"""A release raises every version together, or changes nothing."""

import os
import re
import shutil
import subprocess  # nosec B404 - runs this repo's own script
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
MANIFEST = "plugin/.claude-plugin/plugin.json"
PACKAGE = "app_goblin/__init__.py"
CHANGELOG = "CHANGELOG.md"
FEATURE = "plugin/feature.txt"
RUNNER = "scripts/run_situations.py"
SKILL = "plugin/skills/greet/SKILL.md"
SITUATION = "tests/situations/greet/hello.json"


class Clone:
    """A scratch repo with this repo's release files and a made-up history."""

    def __init__(self, root: Path) -> None:
        """Copy the release files in and commit them as version 0.1.0."""
        self.root = root
        for name in ("scripts/release.sh", RUNNER, MANIFEST, PACKAGE):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, root / name)
        self.put_version("0.1.0")
        (root / CHANGELOG).write_text(
            "# Changelog\n\nIntro.\n\n## 0.1.0 (2026-01-01)\n\n- Added: a start\n",
            encoding="utf-8",
        )
        self.run("git", "init", "--quiet", "--initial-branch=main")
        self.commit("feat: a start")

    def put_version(self, version: str) -> None:
        """Set both version files, whatever this repo's own version is."""
        for name, pattern in (
            (MANIFEST, r'(?<="version": ")[^"]+'),
            (PACKAGE, r'(?<=__version__ = ")[^"]+'),
        ):
            path = self.root / name
            text = path.read_text(encoding="utf-8")
            path.write_text(re.sub(pattern, version, text), encoding="utf-8")

    def run(self, *command: str) -> subprocess.CompletedProcess[str]:
        """Run a command here, untouched by the settings of the person testing."""
        names = ("AUTHOR", "COMMITTER")
        identity = {f"GIT_{name}_NAME": "Tester" for name in names}
        identity |= {f"GIT_{name}_EMAIL": "tester@example.com" for name in names}
        return subprocess.run(  # nosec B603 - fixed commands, no outside input
            command,
            cwd=self.root,
            env={
                "PATH": os.environ["PATH"],
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_NOSYSTEM": "1",
            }
            | identity,
            capture_output=True,
            text=True,
            check=False,
        )

    def commit(self, subject: str) -> None:
        """Commit everything in the clone."""
        self.run("git", "add", "--all")
        result = self.run("git", "commit", "--quiet", "--message", subject)
        assert result.returncode == 0, result.stderr

    def change(self, name: str, text: str, subject: str) -> None:
        """Write one file and commit it."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.commit(subject)

    def release(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        """Run the release script."""
        return self.run("bash", "scripts/release.sh", *arguments)

    def read(self, name: str) -> str:
        """Return a file's text."""
        return (self.root / name).read_text(encoding="utf-8")

    def changed_files(self) -> list[str]:
        """Return the files that differ from the last commit."""
        return self.run("git", "diff", "--name-only").stdout.split()

    def newest_entry(self) -> str:
        """Return the top changelog entry with its date taken out."""
        entry = self.read(CHANGELOG).split("\n## ")[1]
        dated = re.fullmatch(r"(\S+) \(\d{4}-\d\d-\d\d\)\n\n(.*)", entry, re.DOTALL)
        assert dated
        return f"{dated[1]}\n{dated[2].strip()}"


@pytest.fixture(name="clone")
def make_clone(tmp_path: Path) -> Clone:
    """Return a scratch repo at version 0.1.0."""
    return Clone(tmp_path)


def test_release_raises_both_versions_and_touches_nothing_else(clone: Clone) -> None:
    """The manifest and the package agree, and only the number changed."""
    manifest, package = clone.read(MANIFEST), clone.read(PACKAGE)

    result = clone.release("0.2.0")

    assert result.returncode == 0, result.stderr
    assert "0.1.0 is now 0.2.0" in result.stdout
    assert clone.read(MANIFEST) == manifest.replace("0.1.0", "0.2.0")
    assert clone.read(PACKAGE) == package.replace("0.1.0", "0.2.0")
    assert sorted(clone.changed_files()) == sorted([CHANGELOG, MANIFEST, PACKAGE])


def test_entry_lists_what_people_get_since_the_last_release(clone: Clone) -> None:
    """Old changes, inside work and changes to other folders stay out."""
    clone.change(FEATURE, "1", "feat(plugin): say hello (#5)")
    clone.change(FEATURE, "2", "fix!: say it once (#6)")
    clone.change(FEATURE, "3", "perf: say it faster (#7)")
    clone.change(FEATURE, "4", "chore: tidy up (#8)")
    clone.change("docs/notes.md", "5", "feat(docs): more notes (#9)")
    clone.change(FEATURE, "6", 'Revert "feat(plugin): say hello (#5)"')
    before = clone.read(CHANGELOG)

    clone.release("0.2.0")

    assert clone.newest_entry() == (
        "0.2.0\n"
        "- Added: say hello (#5)\n"
        "- Fixed: say it once (#6)\n"
        "- Faster: say it faster (#7)\n"
        '- Undone: "feat(plugin): say hello (#5)"'
    )
    intro, _, older = before.partition("## ")
    assert clone.read(CHANGELOG).startswith(intro + "## 0.2.0 (")
    assert clone.read(CHANGELOG).endswith("\n\n## " + older)


def test_a_failing_situation_stops_the_release(clone: Clone) -> None:
    """The skill lost what the situation leans on, so nothing is written."""
    clone.change(SKILL, "Say hello first.", "feat: greet")
    held = '{"said": "hi", "rules": ["Say hello first."]}'
    clone.change(SITUATION, held, "test: hello")
    clone.change(SKILL, "Say goodbye.", "feat: leave")

    result = clone.release("0.2.0")

    assert result.returncode == 1
    assert 'greet/hello: FAILED, for "hi"' in result.stderr
    assert "Not released: a skill that changed" in result.stderr
    assert not clone.changed_files()

    clone.change(SKILL, "Say hello first.", "fix: greet again")
    assert clone.release("0.2.0").returncode == 0


def test_second_release_starts_where_the_first_ended(clone: Clone) -> None:
    """A change is announced once."""
    clone.change(FEATURE, "1", "feat: first")
    clone.release("0.2.0")
    clone.commit("chore(release): 0.2.0")
    clone.change(FEATURE, "2", "feat: second")

    clone.release("0.10.0")

    assert clone.newest_entry() == "0.10.0\n- Added: second"


def test_release_without_visible_changes_says_so(clone: Clone) -> None:
    """An entry is never empty."""
    clone.release("0.1.1")

    assert clone.newest_entry() == "0.1.1\n- Nothing you'd notice"


@pytest.mark.parametrize(
    ("current", "asked"),
    [
        ("0.1.0", "0.1.0"),
        ("0.1.0", "0.0.9"),
        ("0.10.0", "0.9.0"),
        ("1.0.0", "0.99.99"),
        ("1.2.3", "1.2.2"),
    ],
)
def test_version_that_is_not_higher_is_refused(
    clone: Clone, current: str, asked: str
) -> None:
    """Nobody would get it, so nothing changes."""
    if current != "0.1.0":
        clone.put_version(current)
        clone.commit(f"chore(release): {current}")

    result = clone.release(asked)

    assert result.returncode == 1
    assert f"{asked} isn't higher than {current}" in result.stderr
    assert not clone.changed_files()


@pytest.mark.parametrize(
    "asked", ["", "2", "0.2", "v0.2.0", "0.2.0-beta", "0.02.0", "0.2.0.0", "0.2.0\n"]
)
def test_text_that_is_not_a_version_is_refused(clone: Clone, asked: str) -> None:
    """Only three plain numbers count."""
    result = clone.release(asked)

    assert result.returncode == 1
    assert "isn't a version" in result.stderr
    assert not clone.changed_files()


def test_versions_that_disagree_are_refused(clone: Clone) -> None:
    """A half-finished release is repaired by a person, not papered over."""
    clone.change(PACKAGE, '__version__ = "0.1.5"\n', "fix: raise one only")

    result = clone.release("0.2.0")

    assert result.returncode == 1
    assert 'the plugin says 0.1.0 and the package says "0.1.5"' in result.stderr
    assert not clone.changed_files()


def test_uncommitted_changelog_is_refused(clone: Clone) -> None:
    """Edits in progress aren't mixed into a release."""
    (clone.root / CHANGELOG).write_text("mine\n", encoding="utf-8")

    result = clone.release("0.2.0")

    assert result.returncode == 1
    assert "aren't committed" in result.stderr
    assert clone.read(CHANGELOG) == "mine\n"


def test_clone_without_its_history_is_refused(clone: Clone, tmp_path: Path) -> None:
    """The entry would silently miss changes."""
    clone.change(FEATURE, "1", "feat: first")
    shallow = tmp_path / "shallow"
    clone.run("git", "clone", "--quiet", "--depth=1", f"file://{tmp_path}", "shallow")

    result = clone.run("bash", str(shallow / "scripts" / "release.sh"), "0.2.0")

    assert result.returncode == 1
    assert "missing history" in result.stderr


def test_help_and_missing_version_explain_themselves(clone: Clone) -> None:
    """Asking for help succeeds, and forgetting the version doesn't."""
    asked, forgot = clone.release("--help"), clone.release()

    assert (asked.returncode, forgot.returncode) == (0, 2)
    assert "Usage: release.sh <version>" in asked.stdout
    assert "Usage: release.sh <version>" in forgot.stderr


def test_documented_undo_works_as_written(clone: Clone) -> None:
    """The steps take back the bad release only, and end on a higher number."""
    page = (ROOT / "docs" / "releasing.md").read_text(encoding="utf-8")
    steps = re.search(
        r"runs this block as it's written\. -->\n```bash\n(.*?)```", page, re.DOTALL
    )
    assert steps
    clone.change(FEATURE, "good", "feat: good")
    clone.release("0.1.1")
    clone.commit("chore(release): 0.1.1")
    clone.change(FEATURE, "bad", "feat: bad")
    clone.change(FEATURE, "worse", "feat: worse")
    clone.change("docs/notes.md", "kept", "docs: notes")
    clone.release("0.2.0")
    clone.commit("chore(release): 0.2.0")
    clone.change("plugin/later.txt", "kept", "feat: later")

    result = clone.run("bash", "-euo", "pipefail", "-c", steps[1])

    assert result.returncode == 0, result.stderr
    assert clone.read(FEATURE) == "good"
    assert clone.read("docs/notes.md") == clone.read("plugin/later.txt") == "kept"
    assert '"version": "0.2.1"' in clone.read(MANIFEST)
    assert clone.newest_entry() == (
        '0.2.1\n- Added: later\n- Undone: "feat: worse"\n- Undone: "feat: bad"'
    )
    assert "## 0.2.0 (" in clone.read(CHANGELOG)
