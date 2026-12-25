"""A pretend pull request 12 for the merge gate's tests to judge."""

from typing import Any

from goblin.gate.parts import PullRequest
from goblin.github.client import Client

from tests.github.fake import Answer, FakeGitHub

COMMIT = "ab" * 20
BASE = "ba" * 20
PULL = PullRequest("o/r", 12, COMMIT, "Make it blue\nCloses #7")
PATH = "/repos/o/r/pulls/12"


def set_pull(fake: FakeGitHub, **changes: Any) -> Client:
    """Answer with an open pull request that's ready to merge."""
    body = {
        "number": 12,
        "title": "Make it blue",
        "body": "Closes #7",
        "state": "open",
        "draft": False,
        "merged_at": None,
        "labels": [],
        "mergeable": True,
        "changed_files": 1,
        "user": {"login": "o"},
        "head": {"ref": "blue", "sha": COMMIT, "repo": {"full_name": "o/r"}},
        "base": {"ref": "main", "sha": BASE, "repo": {"full_name": "o/r"}},
        "html_url": "https://github.com/o/r/pull/12",
    }
    fake.on("GET", PATH, Answer(body=body | changes))
    return Client("not-a-real-key", fake.url)
