"""What GitHub says about checks and comments, for every test that needs it."""

from typing import Any

ON_PULLS = '"on":\n  pull_request:\n    branches: [main]\n'


def check_run(name: str, conclusion: str | None = "success") -> dict[str, Any]:
    """Make up a check. One without a conclusion hasn't finished."""
    return {
        "id": name,
        "name": name,
        "status": "completed" if conclusion else "in_progress",
        "conclusion": conclusion,
        "html_url": "https://github.com/o/r/runs/1",
        "app": {"slug": "github-actions"},
    }


def line_comment(number: int, login: str, answers: int | None = None) -> dict[str, Any]:
    """Make up a comment on a line of code by somebody who works on the repo."""
    return {
        "id": number,
        "in_reply_to_id": answers,
        "user": {"login": login, "type": "User"},
        "author_association": "COLLABORATOR",
        "path": "app/a.py",
        "line": 3,
        "original_line": 3,
        "created_at": "2026-12-25T00:00:00Z",
        "body": "Why?",
        "html_url": "https://github.com/o/r/pull/12",
    }
