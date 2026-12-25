"""The review workflow can't be steered by what it reviews."""

import json
import os
import re
import subprocess  # nosec B404 - runs this repo's own scripts
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).parent.parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
REVIEW = ROOT / "scripts" / "review"
COMMIT = "ab" * 20


def load(path: Path) -> dict[str, Any]:
    """Read a workflow."""
    loaded: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded


def review_job() -> dict[str, Any]:
    """Return the review workflow's one job."""
    job: dict[str, Any] = load(ROOT / ".github/workflows/claude-review.yml")["jobs"][
        "review"
    ]
    return job


def run_script(
    name: str, *args: str, cwd: Path, gh: str = "", **env: str
) -> subprocess.CompletedProcess[str]:
    """Run a review script with a stand-in for GitHub's command line tool."""
    tools = cwd / "tools"
    tools.mkdir(exist_ok=True)
    fake = tools / "gh"
    fake.write_text(f'#!/bin/sh\necho "$@" >> "{cwd}/calls"\n{gh}\n', encoding="utf-8")
    fake.chmod(0o755)
    settings = {
        "REPO": "o/r",
        "COMMIT": COMMIT,
        "BRANCH": "feat/x",
        "RUN_URL": "https://example.com/run",
        "GITHUB_OUTPUT": str(cwd / "output"),
        **env,
        "PATH": f"{tools}:{os.environ['PATH']}",
    }
    return subprocess.run(  # nosec B603 - fixed scripts, test-only input
        [str(REVIEW / name), *args],
        cwd=cwd,
        env=settings,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_outside_actions_are_pinned_to_a_commit(path: Path) -> None:
    """A tag can be moved to different code. A commit can't."""
    uses = [
        step["uses"]
        for job in load(path)["jobs"].values()
        for step in job["steps"]
        if "uses" in step
    ]

    assert uses
    assert [use for use in uses if not re.search(r"@[0-9a-f]{40}$", use)] == []


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_a_pull_request_cannot_rewrite_a_workflow_that_holds_a_key(path: Path) -> None:
    """On a pull request, GitHub runs the workflow as the pull request wrote it."""
    # YAML reads a bare `on` as true.
    workflow: dict[Any, Any] = load(path)
    triggers = workflow.get("on") or workflow[True]

    holds_a_key = "secrets." in path.read_text(encoding="utf-8")
    assert not (holds_a_key and "pull_request" in triggers)


def test_review_runs_main_and_only_reads_the_change() -> None:
    """The first checkout is main, and the change goes in its own folder."""
    checkouts = [
        step["with"]
        for step in review_job()["steps"]
        if "actions/checkout" in step.get("uses", "")
    ]

    assert checkouts[0]["ref"] == "main"
    assert checkouts[1]["path"] == "pr-head"
    assert all(checkout["persist-credentials"] is False for checkout in checkouts)
    commands = " ".join(step.get("run", "") for step in review_job()["steps"])
    assert "pr-head/" not in commands


def test_reviewer_can_only_read() -> None:
    """Whatever a change says, the reviewer has no way to act on it."""
    (step,) = (step for step in review_job()["steps"] if step.get("id") == "claude")

    assert '--allowed-tools "Read,Grep,Glob"' in step["with"]["claude_args"]
    assert "show_full_output" not in step["with"]


def test_job_skips_forks_and_failed_checks() -> None:
    """A stranger's code never meets the key, and broken code costs no review."""
    condition = review_job()["if"]

    assert "head_repository.full_name == github.repository" in condition
    assert "conclusion == 'success'" in condition


def test_no_step_pastes_outside_text_into_a_script() -> None:
    """Values reach scripts as settings, so a branch name can't be a command."""
    commands = [step.get("run", "") for step in review_job()["steps"]]

    assert [command for command in commands if "${{" in command] == []


def test_rules_in_a_change_are_set_aside(tmp_path: Path) -> None:
    """Agent rules in a pull request are readable and never load."""
    head = tmp_path / "pr-head"
    for name in ("CLAUDE.md", "docs/claude.local.md", ".claude/settings.json"):
        (head / name).parent.mkdir(parents=True, exist_ok=True)
        (head / name).write_text("rules", encoding="utf-8")
    (head / "README.md").write_text("hello", encoding="utf-8")

    result = run_script("set_rules_aside.sh", "pr-head", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    left = {str(p.relative_to(head)) for p in head.rglob("*") if p.is_file()}
    assert left == {
        "README.md",
        "CLAUDE.md.under-review.txt",
        "docs/claude.local.md.under-review.txt",
        ".claude.under-review.txt/settings.json",
    }


def test_without_a_token_the_commit_says_what_it_waits_for(tmp_path: Path) -> None:
    """Before the reviewer is connected, nothing fails and nothing passes."""
    gh = 'case "$*" in *pulls*) echo 7 ;; esac'

    result = run_script("gather.sh", cwd=tmp_path, gh=gh, TOKEN_IS_SET="false")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output").read_text(encoding="utf-8") == "ready=false\n"
    calls = (tmp_path / "calls").read_text(encoding="utf-8")
    assert "state=pending" in calls
    assert "state=success" not in calls


def test_an_outdated_commit_is_not_reviewed(tmp_path: Path) -> None:
    """A newer push gets its own review."""
    result = run_script("gather.sh", cwd=tmp_path, TOKEN_IS_SET="true")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output").read_text(encoding="utf-8") == "ready=false\n"


def test_gather_saves_the_change_for_the_reviewer(tmp_path: Path) -> None:
    """The reviewer gets the description and the diff as files."""
    gh = (
        'case "$*" in *compare*) echo diff ;; *pulls/7*) echo "{}" ;; '
        "*pulls*) echo 7 ;; esac"
    )

    result = run_script("gather.sh", cwd=tmp_path, gh=gh, TOKEN_IS_SET="true")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output").read_text(encoding="utf-8") == (
        "ready=true\nnumber=7\n"
    )
    assert (tmp_path / "review/changes.diff").read_text(encoding="utf-8") == "diff\n"


@pytest.mark.parametrize(
    "verdict, state, code",
    [
        ("LGTM", "success", 0),
        ("COMMENTS", "success", 0),
        ("CHANGES_REQUESTED", "failure", 1),
        ("APPROVED", "failure", 1),
    ],
)
def test_the_commit_shows_the_verdict(
    tmp_path: Path, verdict: str, state: str, code: int
) -> None:
    """Only the two good verdicts turn the commit green."""
    review = json.dumps({"verdict": verdict, "reason": "r", "review": "v"})

    result = run_script("post.sh", cwd=tmp_path, REVIEW=review, NUMBER="7")

    assert result.returncode == code, result.stderr
    calls = (tmp_path / "calls").read_text(encoding="utf-8")
    assert f"state={state}" in calls
    assert ("issues/7/comments" in calls) is (verdict != "APPROVED")
