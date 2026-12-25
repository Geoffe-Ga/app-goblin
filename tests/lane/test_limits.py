"""Every limit is in goblin/limits.py, and what goes by it follows."""

from pathlib import Path
from typing import Any

import pytest
import yaml
from goblin import limits
from goblin.limits import fill_limits
from install_scans import WORKFLOW, files

from tests.gate.answers import check_run
from tests.lane.conftest import Ask
from tests.lane.fake_app import FakeApp
from tests.lane.test_open_and_merge import TEXT, options

PLUGIN = Path(__file__).parents[2] / "plugin"
FAILED = [check_run("Tests", "failure")]


def minutes(workflow: str) -> list[Any]:
    """Return the time limit of each job in a workflow."""
    jobs = yaml.safe_load(workflow)["jobs"].values()
    return [job.get("timeout-minutes") for job in jobs]


@pytest.fixture(name="tried")
def make_tried(tmp_path: Path) -> Path:
    """Write down what was tried."""
    path = tmp_path / "tried.md"
    path.write_text("Two shades of blue failed.\n", encoding="utf-8")
    return path


def test_the_limits_are_what_the_plan_says() -> None:
    """Three tries, one at a time, and a run of the checks that ends."""
    assert (limits.TRIES, limits.LANES) == (3, 1)
    assert 0 < limits.CHECK_MINUTES <= 15


@pytest.mark.parametrize("tries", [1, 2, 3])
def test_a_stuck_issue_stops_at_the_limit(
    filed: FakeApp,
    run: Ask,
    tried: Path,
    monkeypatch: pytest.MonkeyPatch,
    tries: int,
) -> None:
    """The step, the check before it's put aside and the note all go by one number."""
    monkeypatch.setattr(limits, "TRIES", tries)
    pull = filed.pull(2)
    park = ("park", 101, "--because", "tries", "--body-file", tried)
    for number in range(1, tries):
        pull.checks = FAILED
        assert run("step")["step"] == "fix"
        assert f"Only {number} of {tries} rounds failed" in run(*park, code=4)
        pull.push(str(number) * 40)
    pull.checks = FAILED

    assert f"{tries} rounds failed." in run("step")["why"]
    run(*park)

    assert f"Put aside after {tries} failed rounds." in filed.said[0]["body"]


def test_the_lane_takes_as_many_as_the_limit_allows(
    filed: FakeApp, run: Ask, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With one open, a second one waits, unless somebody raises the limit."""
    filed.pull(3)
    text = tmp_path / "text.md"
    text.write_text(TEXT, encoding="utf-8")

    said = run("open", *options(text), code=4)
    assert "Pull request #101 is open and builds #3. The limit is 1 at a time" in said

    monkeypatch.setattr(limits, "LANES", 2)
    assert run("open", *options(text))["number"] == 102


def test_the_workflows_get_the_time_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GitHub stops a run that hangs, and the number comes from one place."""
    assert minutes(files()[WORKFLOW].decode()) == [
        limits.PACKAGE_SCAN_MINUTES,
        limits.CLAUDE_SCAN_MINUTES,
    ]
    monkeypatch.setattr(limits, "CLAUDE_SCAN_MINUTES", 7)
    assert minutes(files()[WORKFLOW].decode()) == [limits.PACKAGE_SCAN_MINUTES, 7]


@pytest.mark.parametrize(
    "path",
    sorted((PLUGIN / "templates").rglob("*.yml.tmpl")),
    ids=lambda path: path.name,
)
def test_no_workflow_runs_without_a_limit(path: Path) -> None:
    """GitHub's own limit is six hours."""
    found = minutes(fill_limits(path.read_text(encoding="utf-8")))

    assert found
    assert all(isinstance(limit, int) for limit in found)


def test_only_the_reviewer_has_a_number_of_its_own() -> None:
    """Its files decide what may merge, so nothing changes in them by itself."""
    own = [
        path.name
        for path in (PLUGIN / "templates").rglob("*.yml.tmpl")
        if "timeout-minutes: __" not in path.read_text(encoding="utf-8")
    ]

    assert own == ["claude-review.yml.tmpl"]
