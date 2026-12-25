"""One yes to an epic carries ten merges. A payment nobody listed stops and waits."""

from pathlib import Path
from typing import Any, NamedTuple

import pytest
from goblin.gate.decide import decide
from goblin.github.client import Client
from goblin.github.merge import Approval, Merge, merge_commit

from tests.approvals.apps import MESSAGE, approve, planning
from tests.gate.answers import check_run
from tests.gate.test_agreed import EVERY_ISSUE, LISTED, plan
from tests.gate.test_risk import file
from tests.gate.test_rules import set_issue
from tests.gate.test_verdict_rule import CHECKED, REVIEWS
from tests.github import conftest
from tests.github.fake import Answer, FakeGitHub, issue, set_pages
from tests.review.answers import comment, run
from tests.state.apps import put_file_on_github

fake = conftest.fake_github

CI = ".github/workflows/ci.yml"
RISKS = {
    "E2.3": ("sign-in",),
    "E2.6": ("deleting data",),
    "E2.8": ("new packages", "payments"),
}


class Work(NamedTuple):
    """One issue of the epic, and the files its pull request changes."""

    issue: int
    files: list[dict[str, Any]]

    @property
    def pull(self) -> int:
        """Return the number of its pull request."""
        return self.issue + 100

    @property
    def commit(self) -> str:
        """Return the commit it ends at."""
        return f"{self.issue:040x}"


EPIC = [
    Work(1, [file("app/home.py", "+TITLE = 'Salon'")]),
    Work(2, [file("app/colors.css", "+body { color: plum }")]),
    Work(3, [file("app/login.py", "+check(password)")]),
    Work(4, [file("app/hours.py", "-OPENS = 9", "+OPENS = 8")]),
    Work(5, [file("README.md", "+How to start it")]),
    Work(6, [file("app/tidy.py", "+delete(old_bookings)")]),
    Work(7, [file("tests/test_hours.py", "+assert OPENS == 8")]),
    Work(8, [file("app/deposit.py", "+pay()"), file("requirements.txt", "+cards==1")]),
    Work(9, [file("app/map.py", "+ZOOM = 12")]),
    Work(10, [file("app/hours.py", "-OPENS = 8", "+OPENS = 7")]),
]
UNLISTED = Work(11, [file("app/tips.py", "+charge(tip)")])


@pytest.fixture(name="github")
def make_repo(fake: FakeGitHub, tmp_path: Path) -> FakeGitHub:
    """Agree to the epic, and put the plan and the work on a pretend GitHub."""
    planning(tmp_path).mkdir(parents=True)
    for name in LISTED:
        (planning(tmp_path) / name).write_text("The plan.")
    (planning(tmp_path) / "RISKS.md").write_text(plan(RISKS))
    approve(tmp_path, "epic", *LISTED)
    for path in planning(tmp_path).iterdir():
        put_file_on_github(fake, path.name, path.read_text())
    fake.on("GET", "/repos/o/r", Answer(body={"default_branch": "main"}))
    for work in (*EPIC, UNLISTED):
        set_issue(fake, work.issue)
        open_pull(fake, work)
    issues = [
        issue(work.issue, body=f"<!-- goblin:E2.{work.issue} -->")
        for work in (*EPIC, UNLISTED)
    ]
    set_pages(fake, "/repos/o/r/issues", issues, query=EVERY_ISSUE)
    return fake


def open_pull(fake: FakeGitHub, work: Work) -> None:
    """Open a pull request that's checked, reviewed and ready."""
    path = f"/repos/o/r/pulls/{work.pull}"
    body = {
        "number": work.pull,
        "title": "Do the next piece",
        "body": f"Closes #{work.issue}",
        "state": "open",
        "draft": False,
        "merged_at": None,
        "mergeable": True,
        "changed_files": len(work.files),
        "labels": [],
        "user": {"login": "o"},
        "head": {"ref": "work", "sha": work.commit, "repo": {"full_name": "o/r"}},
        "base": {"ref": "main"},
        "html_url": f"https://github.com/o/r/pull/{work.pull}",
    }
    fake.on("GET", path, Answer(body=body))
    fake.on("PUT", f"{path}/merge", Answer(body={"merged": True, "sha": "ef" * 20}))
    set_pages(fake, f"{path}/files", work.files)
    set_pages(fake, f"{path}/comments", [])
    review = comment(commit=work.commit, run_id=work.pull)
    set_pages(fake, f"/repos/o/r/issues/{work.pull}/comments", [review])
    commit = f"/repos/o/r/commits/{work.commit}"
    set_pages(fake, f"{commit}/check-runs", [check_run("Tests")], inside="check_runs")
    set_pages(fake, f"{commit}/statuses", [])
    checked = {
        "id": work.issue,
        "path": CI,
        "status": "completed",
        "conclusion": "success",
        "head_sha": work.commit,
        "created_at": CHECKED,
    }
    asked = f"head_sha={work.commit}&event=pull_request&"
    runs = "/repos/o/r/actions/runs"
    set_pages(fake, runs, [checked], query=asked, inside="workflow_runs")


@pytest.fixture(name="_checks", autouse=True)
def make_checks(fake: FakeGitHub) -> None:
    """Answer with one workflow for the tests, and a review of every commit."""
    folder = "/repos/o/r/contents/.github/workflows"
    fake.on("GET", folder, Answer(body=[{"path": CI}]))
    content = {"content": "Im9uIjoKICBwdWxsX3JlcXVlc3Q6Cg=="}
    fake.on("GET", f"{folder}/ci.yml", Answer(body=content))
    reviews = [
        run(id=work.pull, display_title=f"Review of {work.commit}")
        for work in (*EPIC, UNLISTED)
    ]
    since = "created=%3E%3D2026-01-01T00%3A00%3A00Z&"
    set_pages(fake, REVIEWS, reviews, query=since, inside="workflow_runs")


def drain(github: FakeGitHub, works: list[Work], message: str | None) -> dict[int, str]:
    """Merge what the gate lets through, and return why the rest waits."""
    client = Client("not-a-real-key", github.url)
    held = {}
    for work in works:
        answer = decide(client, "o/r", work.pull, message=message)
        if answer["safe"]:
            merge = Merge(work.pull, answer["commit"], Approval.GATE)
            merge_commit(client, "o/r", merge)
        else:
            noes = [rule for rule in answer["rules"] if rule["answer"] != "yes"]
            held[work.issue] = " ".join(rule["reason"] for rule in noes)
    return held


def merged(github: FakeGitHub) -> list[tuple[str, str]]:
    """Return each change made on GitHub: where, and at which commit."""
    return [(path, body["sha"]) for _, path, body in github.changes()]


def test_ten_approved_issues_merge_with_no_question(github: FakeGitHub) -> None:
    """Three of them are risky, and the person saw those three on the list."""
    assert not drain(github, EPIC, MESSAGE)

    assert merged(github) == [
        (f"/repos/o/r/pulls/{work.pull}/merge", work.commit) for work in EPIC
    ]


def test_a_payment_that_was_not_listed_waits_and_the_rest_goes_on(
    github: FakeGitHub,
) -> None:
    """The lane says why, and moves on to the next issue."""
    works = [EPIC[1], UNLISTED, EPIC[2]]

    held = drain(github, works, MESSAGE)

    assert held == {
        11: "This waits for the person. It touches payments in app/tips.py. "
        "Their yes to the epic doesn't cover that in this issue."
    }
    assert merged(github) == [
        (f"/repos/o/r/pulls/{work.pull}/merge", work.commit) for work in works[::2]
    ]


def test_without_the_persons_message_the_risky_ones_wait(github: FakeGitHub) -> None:
    """A record in the repo carries the ordinary issues and nothing more."""
    held = drain(github, EPIC[4:6], None)

    assert sorted(held) == [6]
    assert all("anyone can write a record" in reason for reason in held.values())
