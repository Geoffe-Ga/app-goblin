"""The scan goes into an app after a yes, and works there without the plugin."""

import json
import os
import shlex
import subprocess  # nosec B404 - runs this repo's own scripts
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml
from install_scans import WORKFLOW, files, main
from scan_intake import SCANS

from tests.github.fake import FakeGitHub
from tests.scans.conftest import FLAW, Scan, filed

COSTS = """\
## Claude (`claude`)

- **What it costs:** $20 a month.
- **Who charges it:** Anthropic.
- **How to stop it:** Press Cancel.
- **Read:** 2026-12-25 at https://claude.com/pricing

## Checks on a private project (`github-checks`)

- **What it costs:** $12 are free.
- **Who charges it:** GitHub.
- **How to stop it:** Remove the card.
- **Read:** 2026-12-25 at https://docs.github.com/en/billing
"""
TODAY = date(2026, 12, 26)


@pytest.fixture(name="costs")
def cost_notes(tmp_path: Path) -> Path:
    """Write prices that don't get old while the tests stay the same."""
    path = tmp_path / "costs.md"
    path.write_text(COSTS, encoding="utf-8")
    return path


@pytest.fixture(name="repo")
def app_repo(app: Path) -> Path:
    """Make the sample app a repo."""
    (app / ".git").mkdir()
    return app


def workflow() -> dict[str, Any]:
    """Read the workflow as GitHub would."""
    loaded: dict[str, Any] = yaml.safe_load(files()[WORKFLOW])
    return loaded


def steps() -> list[dict[str, Any]]:
    """Return the steps of the job that asks Claude."""
    found: list[dict[str, Any]] = workflow()["jobs"]["claude"]["steps"]
    return found


def test_the_cost_comes_first(
    repo: Path, costs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without the person's yes, it says what it uses and writes nothing."""
    assert main([str(repo)], costs, TODAY) == 0

    said = capsys.readouterr().out
    assert "$20 a month" in said
    assert "$12 are free" in said
    assert "Nothing was written" in said
    assert not (repo / ".github").exists()


def test_an_old_price_is_not_shown(
    repo: Path, costs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A yes to an old price would be a yes to something else."""
    assert main([str(repo)], costs, date(2027, 6, 1)) == 1

    said = capsys.readouterr()
    assert "$20" not in said.out
    assert "Read it again" in said.err


def test_a_yes_installs_it_once(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """It says how to switch it on and how to undo it."""
    assert main([str(repo), "--agreed"]) == 0
    said = capsys.readouterr().out
    assert f"Wrote {WORKFLOW}" in said
    assert "leave the merge to the person" in said
    assert f"delete {WORKFLOW} and .github/scans" in said

    assert main([str(repo), "--agreed"]) == 0
    assert capsys.readouterr().out == "The scans are already installed.\n"


def test_a_changed_file_is_kept(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The person's own rules aren't lost, unless they say so."""
    rules = repo / ".github/scans/rules.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("my rules", encoding="utf-8")

    assert main([str(repo), "--agreed"]) == 1
    assert "already there and differ: .github/scans/rules.md" in capsys.readouterr().err
    assert rules.read_text(encoding="utf-8") == "my rules"

    assert main([str(repo), "--agreed", "--replace"]) == 0
    assert "my rules" not in rules.read_text(encoding="utf-8")


def test_a_folder_that_is_not_a_repo_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong path is caught before anything is written."""
    assert main([str(app), "--agreed"]) == 1
    assert "isn't a repo" in capsys.readouterr().err


def test_the_installed_scan_files_a_planted_flaw(
    repo: Path, fake: FakeGitHub, scan: Scan
) -> None:
    """Both commands from the workflow run there, with no plugin in reach."""
    assert main([str(repo), "--agreed"]) == 0
    commands = [step["run"] for step in steps() if "python3" in step.get("run", "")]
    settings = {
        name: value for name, value in os.environ.items() if name != "PYTHONPATH"
    }

    for command in commands:
        filled = command.replace("$ANSWER_FILE", str(scan(FLAW)))
        _, *words = shlex.split(filled.replace("$SCAN", "security"))
        result = subprocess.run(  # nosec B603 - a fixed script, test-only input
            [sys.executable, *words],
            cwd=repo,
            env=settings,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr

    assert len(commands) == 2
    assert [each["title"] for each in filed(fake)] == [FLAW["title"]]


def test_the_scan_can_only_read() -> None:
    """Whatever a file in the repo says, the scan can't act on it."""
    (step,) = (step for step in steps() if step.get("id") == "claude")
    arguments = step["with"]["claude_args"]

    assert '--allowed-tools "Read,Grep,Glob"' in arguments
    assert "show_full_output" not in step["with"]
    assert json.loads(step["with"]["settings"]) == {
        "permissions": {"blockReadsOutsideWorkingDirectories": True}
    }
    assert workflow()["permissions"] == {}
    allowed = workflow()["jobs"]["claude"]["permissions"]
    assert allowed == {
        "contents": "read",
        "issues": "write",
        "security-events": "write",
    }


def test_what_was_found_stays_out_of_the_log() -> None:
    """Anyone can read a public repo's log, and it shows every setting."""
    everything = files()[WORKFLOW].decode()

    assert "outputs.structured_output" not in everything
    assert [step["run"] for step in steps() if "${{" in step.get("run", "")] == []


def test_claude_runs_only_with_a_token_and_no_pause() -> None:
    """Without the token, each run would fail and send the person a mail."""
    waits = {step["name"]: step["if"] for step in steps()}
    has_token, ready = (
        "env.TOKEN_IS_SET == 'true'",
        "steps.known.outputs.ready == 'true'",
    )

    assert waits["List what scans filed before"] == has_token
    assert waits["Look"] == waits["Check it against the code and file it"] == ready


def test_two_runs_cannot_file_the_same_thing() -> None:
    """The second one starts when the first is done, and so does each scan in it."""
    scans = workflow()["jobs"]["claude"]

    assert workflow()["concurrency"] == {"group": "claude-scan"}
    assert scans["needs"] == "packages"
    assert scans["strategy"]["max-parallel"] == 1


def test_each_scan_has_its_rules() -> None:
    """The workflow, the script and the rules name the same scans."""
    scans = workflow()["jobs"]["claude"]["strategy"]["matrix"]["scan"]
    (step,) = (step for step in steps() if step.get("id") == "claude")

    assert scans == [*SCANS]
    assert ".github/scans/${{ matrix.scan }}.md" in step["with"]["prompt"]
    assert {f".github/scans/{scan}.md" for scan in scans} <= files().keys()


def test_the_packages_need_no_ai() -> None:
    """GitHub's own warnings are exact and free."""
    job = workflow()["jobs"]["packages"]

    assert job["permissions"]["vulnerability-alerts"] == "read"
    assert job["steps"][-1]["run"].endswith("scan_intake.py packages")
    assert "claude" not in str(job["steps"]).lower()
