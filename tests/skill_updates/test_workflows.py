"""The jobs that keep skills in step hold no more rights than they need."""

from typing import Any

import yaml

from tests.review.test_workflow import ROOT, load


def read(name: str) -> dict[str, Any]:
    """Read one of this repo's workflows."""
    return load(ROOT / ".github" / "workflows" / name)


def test_the_weekly_check_can_only_read_the_code_and_write_issues() -> None:
    """It runs main's own script, one run at a time, with GitHub's own key."""
    workflow = read("skill-drift.yml")
    (job,) = workflow["jobs"].values()

    assert set(workflow["on"]) == {"schedule", "workflow_dispatch"}
    assert workflow["concurrency"] == {"group": "skill-drift"}
    assert workflow["permissions"] == {}
    assert job["permissions"] == {"contents": "read", "issues": "write"}
    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert "secrets." not in yaml.safe_dump(workflow)
