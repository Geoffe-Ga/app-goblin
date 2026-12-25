"""A review run and its comment, the way GitHub describes them."""

from typing import Any

from verdict import build_comment

COMMIT = "ab" * 20
START, POSTED, END, LATER = (f"2026-01-01T00:0{n}:00Z" for n in range(4))


def run(**changes: Any) -> dict[str, Any]:
    """Return a finished review of COMMIT, as GitHub describes a run."""
    return {
        "id": 12,
        "path": ".github/workflows/claude-review.yml",
        "event": "workflow_run",
        "display_title": f"Review of {COMMIT}",
        "repository": {"full_name": "o/r"},
        "status": "completed",
        "conclusion": "success",
        "run_attempt": 1,
        "run_started_at": START,
        "updated_at": END,
    } | changes


def comment(
    word: str = "LGTM", commit: str = COMMIT, run_id: int = 12, **changes: Any
) -> dict[str, Any]:
    """Return the comment that run posts, as GitHub describes a comment."""
    fields = {"verdict": word, "reason": "It works.", "review": "Clear."}
    link = f"https://github.com/o/r/actions/runs/{run_id}"
    return {
        "id": 1,
        "user": {"login": "github-actions[bot]"},
        "body": build_comment(fields, commit, link),
        "created_at": POSTED,
        "updated_at": POSTED,
    } | changes
