"""One command before a push finds everything that CI's hooks would."""

import os
import re
import shutil
import subprocess  # nosec B404 - runs this repo's own scripts
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parent.parent
GATES = ("lint", "format", "typecheck", "security", "complexity", "test", "coverage")

# Stands in for pre-commit, which would download every hook. It writes down
# what it's told, one word to a line.
FAKE_PRE_COMMIT = """#!/usr/bin/env bash
printf '%s\\n' "SKIP=$SKIP" "$@" > "$TOLD"
exit "$ANSWER"
"""


class Repo:
    """A scratch repo with the two scripts and a stand-in for the rest."""

    def __init__(self, root: Path) -> None:
        """Copy the scripts in, and make every other check pass."""
        self.root = root / "repo"
        self.told = root / "told.txt"
        self.commands = root / "bin"
        scripts = self.root / "scripts"
        scripts.mkdir(parents=True)
        self.commands.mkdir()
        for name in ("check-all.sh", "hooks.sh"):
            shutil.copy(ROOT / "scripts" / name, scripts / name)
        for gate in GATES:
            self.put_command(scripts / f"{gate}.sh", "#!/usr/bin/env bash\n")
        self.put_command(self.commands / "pre-commit", FAKE_PRE_COMMIT)
        self.run("git", "init", "--quiet")

    def put_command(self, path: Path, text: str) -> None:
        """Write a file that can run."""
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def run(
        self, *command: str, answer: int = 0, **settings: str
    ) -> subprocess.CompletedProcess[str]:
        """Run a command here, untouched by the settings of the person testing."""
        return subprocess.run(  # nosec B603 - fixed commands, no outside input
            command,
            cwd=self.root,
            env={
                "PATH": f"{self.commands}{os.pathsep}{os.environ['PATH']}",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_NOSYSTEM": "1",
                "TOLD": str(self.told),
                "ANSWER": str(answer),
            }
            | settings,
            capture_output=True,
            text=True,
            check=False,
        )


@pytest.fixture(name="repo")
def make_repo(tmp_path: Path) -> Repo:
    """Return a scratch repo where every check passes."""
    return Repo(tmp_path)


def test_a_failed_hook_fails_the_whole_check(repo: Repo) -> None:
    """The other checks pass, and the push still has to wait."""
    result = repo.run("scripts/check-all.sh", answer=1)

    assert result.returncode == 1
    assert "✗ Pre-commit hooks" in result.stdout
    assert f"Passed: {len(GATES)}" in result.stdout


def test_passing_hooks_pass(repo: Repo) -> None:
    """Nothing is in the way of a push."""
    result = repo.run("scripts/check-all.sh")

    assert result.returncode == 0, result.stderr
    assert "✓ Pre-commit hooks passed" in result.stdout


def test_on_github_the_hooks_run_only_in_their_own_job(repo: Repo) -> None:
    """CI runs this script for each Python version, and the hooks once."""
    result = repo.run("scripts/check-all.sh", answer=1, GITHUB_ACTIONS="true")

    assert result.returncode == 0, result.stderr
    assert not repo.told.exists()


def test_a_file_that_git_does_not_know_yet_is_checked(repo: Repo) -> None:
    """CI would be the first to see it otherwise. Ignored files stay out."""
    (repo.root / "known.py").write_text("", encoding="utf-8")
    (repo.root / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    repo.run("git", "add", "--all")
    (repo.root / "brand new.py").write_text("", encoding="utf-8")
    (repo.root / "ignored.py").write_text("", encoding="utf-8")

    assert repo.run("scripts/hooks.sh").returncode == 0

    told = repo.told.read_text(encoding="utf-8").splitlines()
    files = told[told.index("--files") + 1 :]
    assert {"known.py", "brand new.py"} <= set(files)
    assert "ignored.py" not in files


def test_it_runs_the_hooks_that_ci_runs(repo: Repo) -> None:
    """The same command with the same hook left out, or the two could disagree."""
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    [step] = [
        step
        for step in yaml.safe_load(text)["jobs"]["hooks"]["steps"]
        if step.get("name") == "Run hooks"
    ]

    repo.run("scripts/hooks.sh")

    told = repo.told.read_text(encoding="utf-8").splitlines()
    assert told[0] == f"SKIP={step['env']['SKIP']}"
    in_ci = step["run"].replace("--all-files ", "").split()
    assert ["pre-commit", *told[1 : told.index("--files")]] == in_ci


def test_without_pre_commit_it_says_what_to_install(repo: Repo) -> None:
    """Skipping the hooks quietly is how four CI runs failed."""
    for name in ("bash", "dirname", "git", "xargs"):
        found = shutil.which(name)
        assert found
        (repo.commands / name).symlink_to(found)
    (repo.commands / "pre-commit").unlink()

    result = repo.run("bash", "scripts/hooks.sh", PATH=str(repo.commands))

    assert result.returncode == 2
    assert "pip install -r requirements-dev.txt" in result.stderr


@pytest.mark.parametrize("option, code", [("--help", 0), ("--hlep", 2)])
def test_asking_how_it_works_runs_nothing(repo: Repo, option: str, code: int) -> None:
    """Neither does a typo."""
    result = repo.run("scripts/hooks.sh", option)

    assert result.returncode == code
    assert re.search(r"Usage: hooks\.sh|Unknown option", result.stdout + result.stderr)
    assert not repo.told.exists()
