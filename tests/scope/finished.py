"""A finished epic on the pretend GitHub, and the person's private repo beside it.

Epic 1 of o/r has two issues. Pull request 11 built the first after a failed round, and
12 built the second. The epic took a day and a half.
"""

import base64
from typing import Any
from urllib.parse import quote_plus

from tests.github.fake import Answer, FakeGitHub, issue, set_pages
from tests.review.test_trust import comment as verdict
from tests.status.apps import DONE, HOME, put_repo

FILE = f"{HOME}/contents/epics.jsonl"
EPIC = "/repos/o/r/issues/1"
STARTED, MIDDLE, ENDED = (
    "2026-01-01T00:00:00Z",
    "2026-01-01T12:00:00Z",
    "2026-01-02T12:00:00Z",
)
TOOK = {"repo": 7, "epic": 1, "size": 2, "days": 1.5, "checks": 3, "reviews": 3}


def child(number: int, **changes: Any) -> dict[str, Any]:
    """Return an issue of the epic that's done."""
    return issue(number, **DONE | changes)


def pull(number: int, closes: int, **changes: Any) -> dict[str, Any]:
    """Return a merged pull request that built one issue."""
    return {
        "id": 500 + number,
        "number": number,
        "title": "Save a booking",
        "body": f"Closes #{closes}",
        "user": {"login": "o", "type": "User"},
        "author_association": "OWNER",
        "head": {"ref": f"lane/{closes}"},
        "created_at": STARTED,
        "merged_at": MIDDLE,
    } | changes


def check(number: int, branch: str, at: str) -> dict[str, Any]:
    """Return one run of the checks."""
    return {"id": number, "head_branch": branch, "created_at": at}


def put_checks(fake: FakeGitHub, branch: str, *runs: dict[str, Any]) -> None:
    """Pretend that the checks ran on a branch."""
    asked = f"branch={quote_plus(branch)}&event=pull_request&"
    path = "/repos/o/r/actions/runs"
    set_pages(fake, path, [*runs], query=asked, inside="workflow_runs")


def put_children(fake: FakeGitHub, *children: dict[str, Any]) -> None:
    """Pretend that the epic has these issues."""
    set_pages(fake, f"{EPIC}/sub_issues", [*children])


def put_pulls(fake: FakeGitHub, *pulls: dict[str, Any]) -> None:
    """Pretend that the repo has these pull requests."""
    asked = "state=all&sort=created&direction=asc&"
    set_pages(fake, "/repos/o/r/pulls", [*pulls], query=asked)


def put_history(fake: FakeGitHub, text: str) -> None:
    """Pretend that these epics were saved before."""
    held = base64.b64encode(text.encode()).decode()
    fake.on("GET", f"{FILE}?ref=HEAD", Answer(body={"content": held, "sha": "old"}))


def finish_an_epic(fake: FakeGitHub) -> None:
    """Put the epic there, and an empty private repo for what it took."""
    fake.on("GET", "/user", Answer(body={"login": "o"}))
    fake.on("GET", "/repos/o/r", Answer(body={"id": 7}))
    fake.on("GET", EPIC, Answer(body=issue(1)))
    put_repo(fake, "o/app-goblin-apps")
    fake.on("PUT", FILE, Answer(201, {}))
    put_children(fake, child(2), child(3))
    second = {"created_at": MIDDLE, "merged_at": ENDED}
    put_pulls(fake, pull(11, 2), pull(12, 3, **second))
    put_checks(fake, "lane/2", check(1, "lane/2", STARTED), check(2, "lane/2", STARTED))
    put_checks(fake, "lane/3", check(3, "lane/3", MIDDLE))
    talk = [verdict("CHANGES_REQUESTED", id=1), verdict(id=2)]
    set_pages(fake, "/repos/o/r/issues/11/comments", talk)
    set_pages(fake, "/repos/o/r/issues/12/comments", [verdict(id=3)])
