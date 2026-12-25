"""The directory check runs Claude's own check and lists what's still missing."""

import os
import shutil
import subprocess  # nosec B404 - runs this repo's own script
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = "scripts/check_directory.sh"
PAGES = ("LICENSE", "docs/privacy.md", "docs/support.md", "docs/directory/examples.md")
PLUGIN_CHECK = "plugin validate --strict --profile directory plugin"
MARKETPLACE_CHECK = "plugin validate --strict ."

# Stands in for Claude Code, which CI doesn't have. It writes down each check
# it's asked for, and fails the ones the test names.
FAKE_CLAUDE = """#!/usr/bin/env bash
if [[ "$*" == *--help* ]]; then
    echo "$HELP"
    exit 0
fi
echo "$*" >> "$ASKED_FOR"
echo "Claude's own words"
[[ "$*" != "$FAILS" ]]
"""


class Repo:
    """A scratch repo that has everything the directory asks for."""

    def __init__(self, root: Path) -> None:
        """Copy the script in, write each page and put a pretend Claude beside it."""
        self.root = root / "repo"
        self.commands = root / "bin"
        self.asked_for = root / "asked-for.txt"
        for name in (SCRIPT, *PAGES):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("Words.\n", encoding="utf-8")
        shutil.copy(ROOT / SCRIPT, self.root / SCRIPT)
        self.commands.mkdir()
        claude = self.commands / "claude"
        claude.write_text(FAKE_CLAUDE, encoding="utf-8")
        claude.chmod(0o755)

    def check(
        self,
        *arguments: str,
        fails: str = "",
        help_text: str = "--strict --profile",
        path: str | None = None,
        beside: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        """Run the script from another folder, or from its own."""
        bash = shutil.which("bash")
        assert bash
        script = self.root / SCRIPT
        return subprocess.run(  # nosec B603 - fixed command, no outside input
            [bash, script.name if beside else str(script), *arguments],
            cwd=script.parent if beside else self.root.parent,
            env={
                "PATH": path or f"{self.commands}{os.pathsep}{os.environ['PATH']}",
                "ASKED_FOR": str(self.asked_for),
                "FAILS": fails,
                "HELP": help_text,
            },
            capture_output=True,
            text=True,
            check=False,
        )


@pytest.fixture(name="repo")
def make_repo(tmp_path: Path) -> Repo:
    """Return a scratch repo with no gaps."""
    return Repo(tmp_path)


def test_runs_claudes_own_checks_in_strict_mode(repo: Repo) -> None:
    """Both manifests are checked, and the plugin by the directory's rules."""
    result = repo.check()

    assert result.returncode == 0, result.stderr
    assert repo.asked_for.read_text(encoding="utf-8").splitlines() == [
        PLUGIN_CHECK,
        MARKETPLACE_CHECK,
    ]
    assert result.stdout.count("Claude's own words") == 2
    assert "Nothing is missing" in result.stdout


def test_runs_from_its_own_folder_too(repo: Repo) -> None:
    """There, its own name has no folder in it."""
    result = repo.check(beside=True)

    assert result.returncode == 0, result.stderr


def test_lists_every_missing_page_with_its_issue(repo: Repo) -> None:
    """One run shows the whole list, so nobody fixes one gap to meet the next."""
    for name in PAGES:
        (repo.root / name).unlink()

    result = repo.check()

    assert result.returncode == 1
    listed = result.stdout.split("still ask for:\n")[1].splitlines()
    assert listed[:4] == [
        "- A license file: LICENSE (#175)",
        "- A privacy page: docs/privacy.md (#176)",
        "- A support contact: docs/support.md (#177)",
        "- Three example prompts: docs/directory/examples.md (#178)",
    ]


def test_an_empty_page_is_still_missing(repo: Repo) -> None:
    """A file with nothing in it doesn't answer the directory."""
    (repo.root / "docs/privacy.md").write_text("", encoding="utf-8")

    result = repo.check()

    assert result.returncode == 1
    assert "- A privacy page: docs/privacy.md (#176)" in result.stdout


@pytest.mark.parametrize(
    ("fails", "line"),
    [
        (PLUGIN_CHECK, "- A fix in the plugin. Claude's check above says which"),
        (
            MARKETPLACE_CHECK,
            "- A fix in the marketplace file. Claude's check above says which",
        ),
    ],
)
def test_a_failed_check_joins_the_list(repo: Repo, fails: str, line: str) -> None:
    """The other check and the pages are still looked at."""
    (repo.root / "LICENSE").unlink()

    result = repo.check(fails=fails)

    assert result.returncode == 1
    assert line in result.stdout.splitlines()
    assert "- A license file: LICENSE (#175)" in result.stdout
    assert len(repo.asked_for.read_text(encoding="utf-8").splitlines()) == 2


def test_without_claude_code_it_says_so(repo: Repo, tmp_path: Path) -> None:
    """Not being able to look is different from finding nothing."""
    result = repo.check(path=str(tmp_path / "nothing-here"))

    assert result.returncode == 2
    assert result.stdout == ""
    assert "Not checked: this needs Claude Code" in result.stderr


def test_an_old_claude_code_is_asked_to_update(repo: Repo) -> None:
    """Its error about an unknown option would read like a problem in the plugin."""
    result = repo.check(help_text="--strict")

    assert result.returncode == 2
    assert "Run: claude update" in result.stderr
    assert not repo.asked_for.exists()


def test_help_explains_and_checks_nothing(repo: Repo) -> None:
    """Asking how it works doesn't run it."""
    result = repo.check("--help")

    assert result.returncode == 0
    assert "Usage: check_directory.sh" in result.stdout
    assert not repo.asked_for.exists()


def test_refuses_an_option_it_does_not_know(repo: Repo) -> None:
    """A typo doesn't run something else."""
    result = repo.check("--strct")

    assert result.returncode == 2
    assert "Usage: check_directory.sh" in result.stderr
    assert not repo.asked_for.exists()


def test_the_checklist_names_everything_the_script_looks_for() -> None:
    """The page and the script can't drift apart."""
    page = (ROOT / "docs/directory/checklist.md").read_text(encoding="utf-8")

    for name in PAGES:
        assert f"`{name}`" in page
