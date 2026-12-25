"""The weekly updates hold one small key, and only main's own code can use it."""

import re

import pytest
import yaml

from tests.review.test_workflow import ROOT, load

WORKFLOWS = ROOT / ".github" / "workflows"
KEY = "SKILL_UPDATES_TOKEN"


def test_only_the_main_branch_reaches_the_key() -> None:
    """The key is in an environment, and only main's own code may enter that."""
    workflow = load(WORKFLOWS / "skill-updates.yml")
    (job,) = workflow["jobs"].values()

    assert set(workflow["on"]) == {"schedule", "workflow_dispatch"}
    assert workflow["concurrency"] == {"group": "skill-updates"}
    assert workflow["permissions"] == {}
    assert job["permissions"] == {"contents": "read"}
    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert job["environment"] == "skill-updates"


def test_one_step_reads_the_key() -> None:
    """The others run code from outside, so they never see it."""
    workflow = load(WORKFLOWS / "skill-updates.yml")
    (job,) = workflow["jobs"].values()

    (offers,) = (step for step in job["steps"] if step.get("name") == "Offer them")
    assert offers["env"]["GH_TOKEN"] == f"${{{{ secrets.{KEY} }}}}"
    # No other step names it, and there's no other secret in the file.
    whole = yaml.safe_dump(workflow)
    assert (whole.count(KEY), whole.count("secrets.")) == (1, 1)


@pytest.mark.parametrize("name", ["skill-drift", "skill-updates"])
def test_the_page_says_when_each_job_runs(name: str) -> None:
    """Whoever changes the hour changes the page too."""
    (schedule,) = load(WORKFLOWS / f"{name}.yml")["on"]["schedule"]
    minute, hour, *days = schedule["cron"].split()
    page = (ROOT / "docs" / "skill-updates.md").read_text(encoding="utf-8")

    assert days == ["*", "*", "1"]
    assert "Two jobs on GitHub do this every Monday" in page
    found = re.search(rf"`{name}\.yml` [^.`]* at (\d\d):(\d\d) UTC", page)
    assert found
    assert found.groups() == (hour.zfill(2), minute.zfill(2))
