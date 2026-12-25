"""A small app with one planted flaw, and what a scan could say about it."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.github.conftest import fake_github, key
from tests.github.fake import Answer, FakeGitHub, issue, set_pages

__all__ = ["fake_github", "key"]

ISSUES = "/repos/o/r/issues"
OLDEST_FIRST = "state=all&sort=created&direction=asc&"
LABEL = "/repos/o/r/labels/scan"
COMMIT = "ab" * 20
FLAW = {
    "title": "The total is wrong when a cart is empty",
    "file": "src/cart.py",
    "line": 3,
    "code": "    return sum(prices) / len(prices)",
    "problem": "Open an empty cart. The page crashes.",
    "fix": "Return 0 when there are no prices.",
    "severity": "high",
    "hole": False,
}
SOURCE = """\
def average(prices):
    # Each one is in cents.
    return sum(prices) / len(prices)
"""
BOT = {"login": "github-actions[bot]", "type": "Bot"}

Scan = Callable[..., Path]


@pytest.fixture(name="app")
def sample_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stand in the app's folder, the way its workflow does."""
    app = tmp_path / "app"
    (app / "src").mkdir(parents=True)
    (app / "src" / "cart.py").write_text(SOURCE, encoding="utf-8")
    monkeypatch.chdir(app)
    return app


@pytest.fixture(name="_run", autouse=True)
def github_run(
    fake: FakeGitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Set what GitHub sets in a workflow, in a repo with no issues."""
    for name, value in {
        "GITHUB_API_URL": fake.url,
        "GITHUB_OUTPUT": str(tmp_path / "output"),
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REPOSITORY": "o/r",
        "GITHUB_RUN_ID": "77",
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_SHA": COMMIT,
    }.items():
        monkeypatch.setenv(name, value)
    set_privacy(fake, private=True)
    set_issues(fake, [])
    set_pages(fake, ISSUES, [], query="state=open&labels=paused&")
    fake.on("GET", LABEL, Answer(body={"name": "scan", "color": "fbca04"}))
    fake.on("POST", ISSUES, Answer(201, issue(12)))


@pytest.fixture(name="scan")
def scan_log(tmp_path: Path) -> Scan:
    """Save findings the way Claude's action saves its log."""

    def save(*findings: dict[str, Any]) -> Path:
        path = tmp_path / "log.json"
        answer = {"type": "result", "structured_output": {"findings": findings}}
        path.write_text(json.dumps([{"type": "system"}, answer]), encoding="utf-8")
        return path

    return save


def set_privacy(fake: FakeGitHub, *, private: bool) -> None:
    """Say whether anyone can read the repo."""
    facts = {"full_name": "o/r", "default_branch": "main", "private": private}
    fake.on("GET", "/repos/o/r", Answer(body=facts))
    fake.on("GET", "/repos/o/r/commits?per_page=1", Answer(body=[{}]))


def set_issues(fake: FakeGitHub, issues: list[dict[str, Any]]) -> None:
    """Answer with every issue in the repo."""
    set_pages(fake, ISSUES, issues, query=OLDEST_FIRST)


def filed(fake: FakeGitHub) -> list[dict[str, Any]]:
    """Return the issues that were sent to GitHub."""
    return [body for _, path, body in fake.changes() if path == ISSUES]
