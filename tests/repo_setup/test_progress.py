"""Stopping after any step and starting again carries on at the right one."""

import json
from pathlib import Path
from typing import Any

import pytest
import repo_setup

from tests.github.fake import Answer, FakeGitHub
from tests.repo_setup.conftest import COMMIT, Repo

STEPS = ["Starter", "Checks", "First pull request", "Reviewer", "Protection", "Done"]
UPGRADE = "Upgrade to GitHub Pro or make this repository public to enable this feature."
MERGED = {"state": "closed", "merged_at": "2026-01-01T00:00:00Z"}


def ask(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], *more: str
) -> dict[str, Any]:
    """Run the command and return its answer."""
    assert repo_setup.main(["next", "--repo", "o/r", *more], api=fake.url) == 0
    answer: dict[str, Any] = json.loads(capsys.readouterr().out)
    return answer


@pytest.mark.parametrize("done", range(len(STEPS)))
def test_every_step_opens_only_after_the_one_before_it(
    repo: Repo, capsys: pytest.CaptureFixture[str], done: int
) -> None:
    """A new chat knows nothing but what GitHub shows."""
    for finish in repo.in_order()[:done]:
        finish()

    answer = ask(repo.fake, capsys)

    assert [each["step"] for each in answer["proven"]] == STEPS[:done]
    assert all(each["proof"] for each in answer["proven"])
    assert answer["step"] == STEPS[done]
    assert answer["why"]
    assert answer["next"]
    assert not repo.fake.changes()


def test_an_empty_repo_waits_for_the_starter(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub answers 409 to a question about commits there."""
    nothing = Answer(409, {"message": "Git Repository is empty."})
    repo.fake.on("GET", "/repos/o/r/commits?per_page=1", nothing)
    repo.fake.on("GET", "/repos/o/r/git/trees/HEAD?recursive=1", nothing)

    answer = ask(repo.fake, capsys)

    assert (answer["proven"], answer["step"]) == ([], "Starter")
    assert "setup yes" in answer["next"]


def test_an_app_that_waits_in_a_pull_request_is_no_reason_for_a_starter(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whoever made it by hand would get a second app over the first."""
    repo.set_pulls(MERGED, {"state": "open", "merged_at": None})

    answer = ask(repo.fake, capsys)

    assert answer["step"] == "Starter"
    assert answer["why"].endswith("starter app yet. Pull request #2 is open.")
    assert "don't run the starter" in answer["next"]


def test_a_push_that_stopped_halfway_is_not_a_starter(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The workflow alone has nothing to run."""
    repo.hold(".github/workflows/ci.yml", "README.md")

    assert ask(repo.fake, capsys)["step"] == "Starter"


@pytest.mark.parametrize(
    ("status", "conclusion", "said"),
    [
        ("in_progress", None, "still running"),
        ("completed", "failure", "fails these checks: Tests."),
    ],
)
def test_nothing_goes_on_before_the_checks_are_green(
    repo: Repo,
    capsys: pytest.CaptureFixture[str],
    status: str,
    conclusion: str | None,
    said: str,
) -> None:
    """A red start would blame every later change for it."""
    repo.add_starter()
    repo.run_checks(status, conclusion)

    answer = ask(repo.fake, capsys)

    assert answer["step"] == "Checks"
    assert said in answer["why"]


def test_checks_that_never_start_are_named(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Workflows can be turned off, and waiting won't help then."""
    repo.add_starter()

    answer = ask(repo.fake, capsys)

    assert answer["why"] == "No check has run on the main branch yet."
    assert "turn workflows on" in answer["next"]


def test_an_open_first_pull_request_waits_for_the_person(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Opening a second one would leave them with two."""
    repo.add_starter()
    repo.pass_checks()
    repo.set_pulls({"state": "open", "merged_at": None})

    answer = ask(repo.fake, capsys)

    assert answer["step"] == "First pull request"
    assert answer["why"] == "Pull request #1 is open."
    assert "press Merge" in answer["next"]


def test_a_merged_pull_request_without_the_plan_is_not_the_first_one(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A stray fix doesn't bring the plan in."""
    repo.add_starter()
    repo.pass_checks()
    repo.set_pulls(MERGED)

    answer = ask(repo.fake, capsys)

    assert answer["step"] == "First pull request"
    assert answer["why"].startswith("Pull request #1 is merged. The plan isn't on")
    assert answer["next"].startswith("Write no more code yet.")
    assert "with the plan and Claude's reviewer" in answer["next"]


def test_a_plan_that_stays_out_of_the_repo_still_leads_to_the_epic(
    repo: Repo, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Others can read a public repo, and a private plan has no place there."""
    repo.add_starter()
    repo.pass_checks()
    stays = ("--plan-stays", str(app))

    before = ask(repo.fake, capsys, *stays)
    repo.set_pulls(MERGED)
    repo.connect_reviewer()
    repo.lock()
    after = ask(repo.fake, capsys, *stays)

    assert before["step"] == "First pull request"
    assert after["step"] == "Done"
    assert after["proven"][2]["proof"].endswith(f"stays out of the repo, in {app}.")
    assert "file-epic" in after["next"]


def test_a_folder_without_a_scope_is_no_plan_to_go_by(
    repo: Repo, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Naming any folder would otherwise get past the step."""
    command = ["next", "--repo", "o/r", "--plan-stays", str(tmp_path)]

    assert repo_setup.main(command, api=repo.fake.url) == 1
    assert "holds no plan with a SCOPE.md" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["code-review.yml", "claude-code-review.yml"])
def test_a_second_reviewer_is_named_before_the_first_one_is_connected(
    repo: Repo, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """The generator brings one, and Claude Code's own setup another."""
    for finish in repo.in_order():
        finish()
    repo.hold(f".github/workflows/{name}")

    answer = ask(repo.fake, capsys)

    assert answer["step"] == "Reviewer"
    assert f"on the main branch: .github/workflows/{name}." in answer["why"]
    assert "Take it out" in answer["next"]


def test_a_free_private_repo_is_finished_without_a_lock(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing here can lock it, so it says so and doesn't wait for ever."""
    for finish in repo.in_order()[:-1]:
        finish()
    repo.set_rules(Answer(403, {"message": UPGRADE}))

    answer = ask(repo.fake, capsys)

    assert answer["step"] == "Done"
    last = answer["proven"][-1]
    assert last["step"] == "Protection"
    assert "GitHub can't protect the main branch here" in last["proof"]
    assert "Their choices: Make the repo public." in last["proof"]


def test_a_lock_that_cannot_be_read_is_not_taken_as_on(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub also answers 403 when it's asked too often."""
    for finish in repo.in_order()[:-1]:
        finish()
    repo.set_rules(Answer(403, {"message": "Resource not accessible"}))

    answer = ask(repo.fake, capsys)

    assert answer["step"] == "Protection"
    assert "isn't clear" in answer["why"]


def test_a_repo_out_of_reach_is_not_a_step(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It has its own exit code, so nobody makes a second repo."""
    assert repo_setup.main(["next", "--repo", "o/r"], api=fake.url) == 3
    assert "o/r" in capsys.readouterr().err


def test_without_a_key_nothing_is_asked(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The message says what's missing."""
    monkeypatch.delenv("GH_TOKEN")

    assert repo_setup.main(["next", "--repo", "o/r"], api=fake.url) == 1
    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"
    assert not fake.received


def test_the_newest_commit_is_the_one_that_counts(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """An older green commit says nothing about the app today."""
    repo.add_starter()
    repo.pass_checks()

    [_, checks] = ask(repo.fake, capsys)["proven"]

    assert checks["proof"].endswith(f"on commit {COMMIT[:7]}.")
