"""An app whose scope is settled, and a pretend GitHub that holds its repo."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import spec
from goblin.approvals.source import Source, Yes
from goblin.approvals.store import ask, record
from goblin.setup.choices import PAGE, Choices, save_page

from tests.github.fake import Answer, FakeGitHub, running, set_pages
from tests.spec.conftest import read_example

COMMIT, REVIEWED = "ab" * 20, "cd" * 20
ON_COMMIT = f"/repos/o/r/commits/{COMMIT}"
SCOPE_YES, SETUP_YES = "msg_1", "msg_2"
BOTH = (("python", "backend"), ("typescript", "frontend"))


@pytest.fixture(name="app")
def make_planned_app(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """Make an app whose scope has a yes and whose repo isn't chosen yet."""
    app = tmp_path / "salon"
    kept = app / "docs/goblin"
    kept.mkdir(parents=True)
    (kept / "spec.json").write_text(json.dumps(read_example()), encoding="utf-8")
    assert spec.main(["write", "--folder", str(app)]) == 0
    (kept / "SPEC.md").write_text("**This is the plan.**\n", encoding="utf-8")
    (kept / "SCOPE.md").write_text("Booking: Lean\n", encoding="utf-8")
    ask(app, "scope")
    record(app, "scope", Yes(SCOPE_YES, Source.CHAT))
    capsys.readouterr()
    return app


@pytest.fixture(name="agreed")
def make_agreed_app(app: Path) -> Path:
    """Make an app whose repo setup has a yes too."""
    save_page(app, Choices("o/salon", "private", BOTH))
    ask(app, "setup", [PAGE])
    record(app, "setup", Yes(SETUP_YES, Source.CHAT))
    return app


@pytest.fixture(name="fake")
def pretend_github(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    """Run a pretend GitHub, with a key that opens nothing."""
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.setenv(name, "*")
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with running() as fake:
        yield fake


class Repo:
    """A pretend repo, o/r, that goes through the setup one step at a time."""

    def __init__(self, fake: FakeGitHub) -> None:
        """Start with a repo that holds one file and nothing else."""
        self.fake = fake
        self.files: list[str] = []
        facts = {
            "full_name": "o/r",
            "default_branch": "main",
            "private": False,
            "permissions": {"push": True},
        }
        fake.on("GET", "/repos/o/r", Answer(body=facts))
        fake.on("GET", "/repos/o/r/commits?per_page=1", Answer(body=[{}]))
        fake.on("GET", "/repos/o/r/commits/HEAD", Answer(body={"sha": COMMIT}))
        set_pages(fake, f"{ON_COMMIT}/check-runs", [], inside="check_runs")
        set_pages(fake, f"{ON_COMMIT}/statuses", [])
        set_pages(fake, "/repos/o/r/pulls", [], query="state=all&")
        self.hold("README.md")
        self.set_rules(Answer(body=[]))
        nothing_older = Answer(body={"protection": {}})
        fake.on("GET", "/repos/o/r/branches/main", nothing_older)

    def in_order(self) -> list[Callable[[], None]]:
        """Return what finishes each step, first to last."""
        return [
            self.add_starter,
            self.pass_checks,
            self.merge_first_pull,
            self.connect_reviewer,
            self.lock,
        ]

    def hold(self, *names: str) -> None:
        """Put these files on the main branch, beside what's there."""
        self.files += names
        tree = [{"path": name, "sha": "0", "type": "blob"} for name in self.files]
        address = "/repos/o/r/git/trees/HEAD?recursive=1"
        self.fake.on("GET", address, Answer(body={"tree": tree}))

    def add_starter(self) -> None:
        """Push the starter app."""
        self.hold(".github/workflows/ci.yml", "scripts/check-all.sh")

    def run_checks(self, status: str, conclusion: str | None) -> None:
        """Put one check on the newest commit."""
        run = {
            "id": 1,
            "name": "Tests",
            "status": status,
            "conclusion": conclusion,
            "html_url": "https://github.com/o/r/actions/runs/1/job/1",
            "app": {"slug": "github-actions"},
        }
        address = f"{ON_COMMIT}/check-runs"
        set_pages(self.fake, address, [run], inside="check_runs")

    def pass_checks(self) -> None:
        """Turn the main branch green."""
        self.run_checks("completed", "success")

    def set_pulls(self, *pulls: dict[str, Any]) -> None:
        """Give the repo these pull requests, from its owner."""
        made = [
            {
                "id": 700 + number,
                "number": number,
                "html_url": f"https://github.com/o/r/pull/{number}",
                "user": {"type": "User"},
                "author_association": "OWNER",
            }
            | pull
            for number, pull in enumerate(pulls, start=1)
        ]
        set_pages(self.fake, "/repos/o/r/pulls", made, query="state=all&")

    def merge_first_pull(self) -> None:
        """Merge the pull request with the plan in it."""
        self.set_pulls({"state": "closed", "merged_at": "2026-01-01T00:00:00Z"})
        self.hold("docs/goblin/SPEC.md", "docs/goblin/SETUP.md")

    def connect_reviewer(self) -> None:
        """Let one review end with a verdict."""
        workflow = "/repos/o/r/actions/workflows/claude-review.yml"
        run = {
            "id": 5,
            "display_title": f"Review of {REVIEWED}",
            "status": "completed",
            "conclusion": "success",
            "html_url": "https://github.com/o/r/actions/runs/5",
            "run_started_at": "2026-01-01T00:00:00Z",
        }
        verdict = {
            "context": "Claude review",
            "description": "Looks good",
            "target_url": run["html_url"],
            "created_at": "2026-01-01T00:05:00Z",
        }
        self.fake.on("GET", workflow, Answer(body={"state": "active"}))
        runs = Answer(body={"workflow_runs": [run]})
        self.fake.on("GET", f"{workflow}/runs?per_page=100", runs)
        address = f"/repos/o/r/commits/{REVIEWED}/statuses?per_page=100"
        self.fake.on("GET", address, Answer(body=[verdict]))

    def set_rules(self, answer: Answer) -> None:
        """Set what GitHub says about the main branch's rules."""
        self.fake.on("GET", "/repos/o/r/rules/branches/main", answer)

    def lock(self) -> None:
        """Turn the lock on."""
        self.set_rules(Answer(body=[{"type": "required_status_checks"}]))


@pytest.fixture(name="repo")
def make_repo(fake: FakeGitHub) -> Repo:
    """Make a pretend repo that nobody has set up yet."""
    return Repo(fake)
