"""The weekly updates hold one small key, and only main's own code can use it."""

import yaml

from tests.review.test_workflow import ROOT, load


def test_only_the_main_branch_reaches_the_key() -> None:
    """The key is in an environment, and one step reads it."""
    workflow = load(ROOT / ".github" / "workflows" / "skill-updates.yml")
    (job,) = workflow["jobs"].values()

    assert set(workflow["on"]) == {"schedule", "workflow_dispatch"}
    assert workflow["concurrency"] == {"group": "skill-updates"}
    assert workflow["permissions"] == {}
    assert job["permissions"] == {"contents": "read"}
    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert job["environment"] == "skill-updates"
    assert yaml.safe_dump(workflow).count("secrets.") == 1
    assert "secrets.SKILL_UPDATES_TOKEN" in job["steps"][-1]["env"]["GH_TOKEN"]
