"""The person hears which step is missing, and only that one."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import reviewer_status

from tests.github.fake import Answer, FakeGitHub, running

ROOT = Path(__file__).parents[2]
COMMIT = "ab" * 20
WORKFLOW = "/repos/o/r/actions/workflows/claude-review.yml"
RUNS = f"{WORKFLOW}/runs?per_page=100"
STATUSES = f"/repos/o/r/commits/{COMMIT}/statuses?per_page=100"
RUN_URL = "https://github.com/o/r/actions/runs/12"


@pytest.fixture(name="fake")
def ready_repo(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    """Pretend to be a repo that has the workflow and no reviews yet."""
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    with running() as fake:
        fake.on("GET", "/repos/o/r", Answer(body={"full_name": "o/r"}))
        fake.on("GET", WORKFLOW, Answer(body={"state": "active"}))
        fake.on("GET", RUNS, Answer(body={"workflow_runs": []}))
        yield fake


def run(**changes: Any) -> dict[str, Any]:
    """Return a finished review run, as GitHub describes one."""
    return {
        "id": 12,
        "display_title": f"Review of {COMMIT}",
        "status": "completed",
        "conclusion": "success",
        "html_url": RUN_URL,
        "run_started_at": "2026-01-01T00:01:00Z",
    } | changes


def reviewed(fake: FakeGitHub, said: str, **changes: Any) -> None:
    """Pretend one review ran and left this text on its commit."""
    status = {
        "context": "Claude review",
        "description": said,
        "target_url": RUN_URL,
        "created_at": "2026-01-01T00:02:00Z",
    }
    other = status | {"context": "CI", "description": "Looks good"}
    fake.on("GET", RUNS, Answer(body={"workflow_runs": [run(**changes)]}))
    fake.on("GET", STATUSES, Answer(body=[other, status]))


def ask(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], *more: str
) -> dict[str, Any]:
    """Run the script and return its answer."""
    assert reviewer_status.main(["o/r", *more], api=fake.url) == 0
    answer: dict[str, Any] = json.loads(capsys.readouterr().out)
    return answer


def test_without_the_workflow_the_step_is_to_install_it(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The first step comes first, whatever else is missing."""
    fake.on("GET", WORKFLOW, Answer(404, {"message": "Not Found"}))

    answer = ask(fake, capsys)

    assert (answer["connected"], answer["step"]) == (False, "install")


def hold_workflows(fake: FakeGitHub, *names: str) -> None:
    """Put these workflows on the main branch."""
    held = [{"path": f".github/workflows/{name}"} for name in names]
    fake.on("GET", "/repos/o/r/contents/.github/workflows", Answer(body=held))


def test_a_second_review_comes_out_before_anything_waits_for_this_one(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its file can fail the checks, and this review only starts once they pass."""
    reviewed(fake, "Waiting for the reviewer to be connected")
    hold_workflows(fake, "ci.yml", "claude.yml", "claude-code-review.yml")

    answer = ask(fake, capsys, "--try-again")

    assert (answer["connected"], answer["step"]) == (False, "take out")
    assert answer["next"].startswith(
        "Take .github/workflows/claude-code-review.yml out"
    )
    assert not fake.changes()


def test_a_second_review_does_not_undo_a_connection(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Someone may want both, so it's said and nothing waits for it."""
    reviewed(fake, "Looks good")
    hold_workflows(fake, "code-review.yml", "claude-review.yml")

    answer = ask(fake, capsys)

    assert (answer["connected"], answer["step"]) == (True, "done")
    assert "Take .github/workflows/code-review.yml out" in answer["next"]


def test_a_workflow_that_only_answers_is_no_second_review(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person may use it to ask Claude something on GitHub."""
    hold_workflows(fake, "claude.yml", "claude-review.yml")

    assert ask(fake, capsys)["step"] == "open a pull request"


def test_a_workflow_that_is_off_is_named(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub turns a workflow off by itself in some repos."""
    fake.on("GET", WORKFLOW, Answer(body={"state": "disabled_manually"}))

    assert ask(fake, capsys)["step"] == "turn on"


@pytest.mark.parametrize(
    "runs",
    [
        [],
        [run(conclusion="skipped")],
        [run(conclusion="cancelled")],
        [run(display_title="Something else")],
    ],
)
def test_before_any_review_the_step_is_a_pull_request(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], runs: list[dict[str, Any]]
) -> None:
    """Nothing can be checked until one review has tried to run."""
    fake.on("GET", RUNS, Answer(body={"workflow_runs": runs}))

    assert ask(fake, capsys)["step"] == "open a pull request"


def test_without_a_token_the_step_is_the_token(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says where the token goes, and that it never goes in the chat."""
    reviewed(fake, "Waiting for the reviewer to be connected")

    answer = ask(fake, capsys)

    assert (answer["connected"], answer["step"]) == (False, "token")
    assert "CLAUDE_CODE_OAUTH_TOKEN" in answer["next"]
    assert "https://github.com/o/r/settings/secrets/actions/new" in answer["next"]
    assert "never in the chat" in answer["next"]


@pytest.mark.parametrize(
    "said", ["Looks good", "Good, with comments to file", "Changes requested"]
)
def test_a_review_with_a_verdict_means_connected(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], said: str
) -> None:
    """Even a review that asks for changes proves the connection works."""
    reviewed(fake, said)

    assert ask(fake, capsys) == {
        "connected": True,
        "step": "done",
        "next": "The reviewer is connected. Nothing is left to do.",
        "run": RUN_URL,
    }


@pytest.mark.parametrize(
    "said", ["The review ended without a verdict", "Reviewing this commit"]
)
def test_a_review_that_broke_off_points_at_its_log(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], said: str
) -> None:
    """A wrong token looks like this, and so does a used-up limit."""
    reviewed(fake, said, conclusion="failure")

    answer = ask(fake, capsys)

    assert (answer["connected"], answer["step"]) == (False, "read the log")
    assert answer["run"] == RUN_URL


def test_a_running_review_is_waited_for(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Half a review proves nothing yet."""
    reviewed(fake, "Reviewing this commit", status="in_progress", conclusion=None)

    assert ask(fake, capsys)["step"] == "wait"


def test_a_review_in_progress_does_not_hide_one_that_worked(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """In a busy repo, some review is always running."""
    reviewed(fake, "Looks good")
    busy = run(id=13, status="queued", conclusion=None)
    fake.on("GET", RUNS, Answer(body={"workflow_runs": [busy, run()]}))

    assert ask(fake, capsys)["connected"] is True


def test_a_run_that_reviewed_nothing_is_passed_over(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A pull request that merged first leaves a run with no answer."""
    reviewed(fake, "Looks good")
    late = run(id=13, display_title=f"Review of {'cd' * 20}")
    fake.on("GET", RUNS, Answer(body={"workflow_runs": [late, run()]}))
    fake.on(
        "GET", f"/repos/o/r/commits/{'cd' * 20}/statuses?per_page=100", Answer(body=[])
    )

    assert ask(fake, capsys)["connected"] is True


@pytest.mark.parametrize(
    "said",
    [
        "Waiting for the reviewer to be connected",
        "The review ended without a verdict",
    ],
)
def test_the_last_review_can_be_tried_again(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], said: str
) -> None:
    """After the token is saved, this proves it without a new pull request."""
    reviewed(fake, said)
    fake.on("POST", "/repos/o/r/actions/runs/12/rerun", Answer(201))

    answer = ask(fake, capsys, "--try-again")

    assert (answer["connected"], answer["step"]) == (False, "wait")
    assert [r.path for r in fake.received if r.method == "POST"] == [
        "/repos/o/r/actions/runs/12/rerun"
    ]


def test_a_repeat_that_reviewed_nothing_asks_for_a_pull_request(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its pull request had closed, so the old answer says nothing about the token."""
    reviewed(
        fake,
        "Waiting for the reviewer to be connected",
        run_started_at="2026-01-01T00:03:00Z",
    )

    answer = ask(fake, capsys)

    assert answer["step"] == "open a pull request"
    assert "still open" in answer["next"]


def test_a_repeat_that_github_refuses_is_left_to_the_person(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Duet's own GitHub key may not repeat a run."""
    reviewed(fake, "Waiting for the reviewer to be connected")
    path = "/repos/o/r/actions/runs/12/rerun"
    fake.on("POST", path, Answer(403, {"message": "Not permitted"}))

    answer = ask(fake, capsys, "--try-again")

    assert (answer["connected"], answer["step"]) == (False, "repeat by hand")
    assert answer["run"] == RUN_URL


def test_another_failure_to_repeat_is_reported(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only a refusal has a way round it."""
    reviewed(fake, "Waiting for the reviewer to be connected")
    path = "/repos/o/r/actions/runs/12/rerun"
    fake.on("POST", path, Answer(500, {"message": "Oops"}))

    assert reviewer_status.main(["o/r", "--try-again"], api=fake.url) == 1
    assert "Oops" in capsys.readouterr().err


def test_a_working_reviewer_is_not_run_again(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each review uses some of the person's Claude plan."""
    reviewed(fake, "Looks good")

    assert ask(fake, capsys, "--try-again")["connected"] is True
    assert [r for r in fake.received if r.method == "POST"] == []


def test_a_rate_limit_is_neither_lack_of_access_nor_a_step(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Waiting helps, so the person isn't sent to do something."""
    limit = Answer(403, {"message": "API rate limit exceeded"})
    reviewed(fake, "Waiting for the reviewer to be connected")
    fake.on("POST", "/repos/o/r/actions/runs/12/rerun", limit)

    assert reviewer_status.main(["o/r", "--try-again"], api=fake.url) == 1

    fake.on("GET", "/repos/o/r", limit)

    assert reviewer_status.main(["o/r"], api=fake.url) == 1
    said = "GitHub answered 403: API rate limit exceeded\n"
    assert capsys.readouterr().err == said * 2


def test_a_repo_out_of_reach_is_not_a_missing_step(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub answers 404 for both, and the advice is different."""
    fake.on("GET", "/repos/o/r", Answer(404, {"message": "Not Found"}))

    assert reviewer_status.main(["o/r"], api=fake.url) == 3
    assert "Can't reach o/r" in capsys.readouterr().err


def test_a_failure_at_github_is_reported(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """An unknown answer is never read as a missing step."""
    fake.on("GET", WORKFLOW, Answer(500, {"message": "Oops"}))

    assert reviewer_status.main(["o/r"], api=fake.url) == 1
    assert "Oops" in capsys.readouterr().err


def test_without_a_github_key_it_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing can be checked without one."""
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    assert reviewer_status.main(["o/r"]) == 1
    assert "No GitHub key" in capsys.readouterr().err


def test_it_knows_every_text_the_review_leaves_on_a_commit() -> None:
    """New words there would otherwise be read as a broken review."""
    scripts = ROOT / "scripts" / "review"
    text = "".join((scripts / n).read_text("utf-8") for n in ("gather.sh", "post.sh"))
    said = set(re.findall(r'set_status\.sh" \w+ "([^"]+)"', text))

    assert said == {
        reviewer_status.WAITING,
        *reviewer_status.VERDICTS,
        *reviewer_status.BROKE_OFF,
    }
