"""Every check on one commit is seen, and no checks is never a pass."""

import json
from itertools import starmap
from typing import Any

import github
import pytest

from tests.github.fake import Answer, FakeGitHub, set_pages

COMMIT = "ab" * 20
RUNS = f"/repos/o/r/commits/{COMMIT}/check-runs"
STATUSES = f"/repos/o/r/commits/{COMMIT}/statuses"
JOB = "/repos/o/r/actions/jobs/7"
# Put together here, so no line of this file looks like a key to a scanner.
BEGIN, END = (f"-----{word} RSA PRIVATE KEY-----" for word in ("BEGIN", "END"))
INSIDE = "MIIE" + "c3D4" * 10
TOKEN = "ghp_" + "a1B2" * 9


@pytest.fixture(name="_key", autouse=True)
def key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the script a key that opens nothing."""
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")


def check_run(number: int, conclusion: str | None, **changes: Any) -> dict[str, Any]:
    """Make up a check run. One without a conclusion hasn't finished."""
    return {
        "id": number,
        "name": f"Check {number}",
        "status": "completed" if conclusion else "in_progress",
        "conclusion": conclusion,
        "html_url": f"https://github.com/o/r/runs/{number}",
        "app": {"slug": "github-actions"},
    } | changes


def status(number: int, state: str, context: str = "Review") -> dict[str, Any]:
    """Make up a commit status, the older way to report a check."""
    return {
        "id": number,
        "context": context,
        "state": state,
        "target_url": f"https://example.com/{number}",
        "creator": {"login": "github-actions[bot]"},
    }


def set_checks(
    fake: FakeGitHub, runs: list[dict[str, Any]], statuses: list[dict[str, Any]]
) -> None:
    """Answer with these checks on the commit."""
    set_pages(fake, RUNS, runs, inside="check_runs")
    set_pages(fake, STATUSES, statuses)


def run(fake: FakeGitHub, capsys: pytest.CaptureFixture[str], *command: str) -> Any:
    """Run a command that should work, and return its answer."""
    code = github.main(["check", *command], api=fake.url)
    captured = capsys.readouterr()
    assert (code, captured.err) == (0, "")
    return json.loads(captured.out)


def test_list_shows_each_check_and_who_reported_it(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Check runs and statuses are one list to the person who reads them."""
    set_checks(fake, [check_run(7, "timed_out")], [status(8, "success")])

    assert run(fake, capsys, "list", "o/r", COMMIT) == {
        "commit": COMMIT,
        "state": "failed",
        "checks": [
            {
                "name": "Check 7",
                "state": "failed",
                "result": "timed_out",
                "by": "github-actions",
                "id": 7,
                "url": "https://github.com/o/r/runs/7",
            },
            {
                "name": "Review",
                "state": "passed",
                "result": "success",
                "by": "github-actions[bot]",
                "id": 8,
                "url": "https://example.com/8",
            },
        ],
    }


def test_a_commit_with_no_checks_yet_is_none(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing has failed, and nothing has passed either."""
    set_checks(fake, [], [])

    answer = run(fake, capsys, "list", "o/r", COMMIT)

    assert answer == {"commit": COMMIT, "state": "none", "checks": []}


@pytest.mark.parametrize(
    "results, state",
    [
        (["success"], "passed"),
        (["success", "skipped", "neutral"], "passed"),
        (["skipped", "neutral"], "none"),
        (["success", None], "pending"),
        ([None, "failure"], "failed"),
        (["success", "cancelled"], "failed"),
        (["success", "action_required"], "failed"),
        (["success", "stale"], "failed"),
        (["success", "a word GitHub adds later"], "failed"),
    ],
)
def test_the_commit_passes_only_when_something_passed_and_nothing_is_left(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    results: list[str | None],
    state: str,
) -> None:
    """A skipped check proves nothing, so skipped ones alone aren't a pass."""
    runs = list(starmap(check_run, enumerate(results, 1)))
    set_checks(fake, runs, [])

    assert run(fake, capsys, "list", "o/r", COMMIT)["state"] == state


@pytest.mark.parametrize("word", ["queued", "waiting", "requested", "pending"])
def test_a_check_that_has_not_finished_is_pending(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], word: str
) -> None:
    """GitHub has many words for not yet."""
    set_checks(fake, [check_run(1, None, status=word)], [])

    answer = run(fake, capsys, "list", "o/r", COMMIT)

    assert answer["state"] == "pending"
    assert answer["checks"][0]["result"] == word


@pytest.mark.parametrize(
    "words, state",
    [
        (["success"], "passed"),
        (["pending"], "pending"),
        (["error"], "failed"),
        (["failure"], "failed"),
        # GitHub keeps every status, newest first. Only the newest counts.
        (["success", "failure", "pending"], "passed"),
        (["pending", "success"], "pending"),
    ],
)
def test_the_newest_status_of_a_name_counts(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], words: list[str], state: str
) -> None:
    """A review that started again isn't done, whatever the last one said."""
    statuses = [status(90 - place, word) for place, word in enumerate(words)]
    set_checks(fake, [], statuses)

    answer = run(fake, capsys, "list", "o/r", COMMIT)

    assert answer["state"] == state
    assert [check["id"] for check in answer["checks"]] == [90]


def test_checks_past_the_first_page_count(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The one failure among 120 checks may come last."""
    runs = [check_run(number, "success") for number in range(1, 120)]
    set_checks(fake, [*runs, check_run(120, "failure")], [])

    answer = run(fake, capsys, "list", "o/r", COMMIT)

    assert answer["state"] == "failed"
    assert len(answer["checks"]) == 120


def test_a_missing_check_fails_the_run(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub says how many there are, so one that's left out shows."""
    page = {"total_count": 2, "check_runs": [check_run(1, "success")]}
    set_checks(fake, [], [])
    fake.on("GET", f"{RUNS}?per_page=100&page=1", Answer(body=page))
    empty = {"total_count": 2, "check_runs": []}
    fake.on("GET", f"{RUNS}?per_page=100&page=2", Answer(body=empty))

    assert github.main(["check", "list", "o/r", COMMIT], api=fake.url) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "GitHub counts 2 items and sent 1" in captured.err


@pytest.mark.parametrize("reporter", [{"app": None}, {"app": {}}])
def test_a_check_by_nobody_is_still_listed(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], reporter: dict[str, Any]
) -> None:
    """An app that's gone leaves its checks behind."""
    set_checks(fake, [check_run(1, "success", **reporter)], [])

    assert run(fake, capsys, "list", "o/r", COMMIT)["checks"][0]["by"] is None


@pytest.mark.parametrize("commit", ["main", "abababa", COMMIT.upper(), COMMIT + "a"])
def test_only_a_full_commit_is_accepted(fake: FakeGitHub, commit: str) -> None:
    """A branch can move between the question and the answer."""
    with pytest.raises(SystemExit) as caught:
        github.main(["check", "list", "o/r", commit], api=fake.url)

    assert caught.value.code == 2
    assert not fake.received


def set_log(fake: FakeGitHub, log: str, state: str = "completed") -> None:
    """Answer with a job and its log."""
    job = {"name": "Tests", "conclusion": "failure", "head_sha": COMMIT}
    fake.on("GET", JOB, Answer(body=job | {"status": state}))
    fake.on("GET", f"{JOB}/logs", Answer(body=log))


def test_log_returns_the_last_200_lines(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """What failed is near the end, and the times and colors only get in the way."""
    stamp = "2026-12-25T01:56:56.1542477Z "
    lines = [f"{stamp}\x1b[31mline {number}\x1b[0m" for number in range(1, 251)]
    set_log(fake, "\ufeff" + "\r\n".join(lines) + "\r\n")

    answer = run(fake, capsys, "log", "o/r", "7")

    expected = [f"line {number}" for number in range(51, 251)]
    assert answer == {
        "job": 7,
        "name": "Tests",
        "result": "failure",
        "commit": COMMIT,
        "lines": expected,
        "left_out": 50,
    }


def test_a_short_log_comes_back_whole(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing is left out, and the script says so."""
    set_log(fake, "one\n\ntwo\n")

    answer = run(fake, capsys, "log", "o/r", "7")

    assert (answer["lines"], answer["left_out"]) == (["one", "", "two"], 0)


def test_more_lines_can_be_asked_for(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Cleaning up can push the failure further from the end."""
    set_log(fake, "\n".join(str(number) for number in range(300)))

    answer = run(fake, capsys, "log", "o/r", "7", "--lines", "299")

    assert (len(answer["lines"]), answer["left_out"]) == (299, 1)


def test_secrets_in_a_log_are_hidden(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub hides only the secrets it knows about."""
    stamp = "2026-12-25T01:56:56.1542477Z "
    log = [f"using {TOKEN}", BEGIN, INSIDE, END, "after", f"again {TOKEN}"]
    set_log(fake, "\n".join(stamp + line for line in log))

    answer = run(fake, capsys, "log", "o/r", "7")

    assert answer["lines"] == ["using (hidden)", "(hidden)", "after", "again (hidden)"]


def test_a_private_key_cut_off_by_the_end_is_hidden(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A job that dies while it prints a key never prints the last line of it."""
    set_log(fake, f"{BEGIN}\n{INSIDE}")

    assert run(fake, capsys, "log", "o/r", "7")["lines"] == ["(hidden)"]


def test_a_key_that_starts_before_the_last_lines_is_hidden(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Hiding comes before cutting, or half a key would look like any words."""
    set_log(fake, "\n".join([BEGIN, *[INSIDE] * 5, END, "after"]))

    answer = run(fake, capsys, "log", "o/r", "7", "--lines", "4")

    assert answer["lines"] == ["(hidden)", "after"]


def test_a_job_that_is_still_running_has_no_log(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub would answer 404, which reads as if the job weren't there."""
    set_log(fake, "", state="in_progress")

    assert github.main(["check", "log", "o/r", "7"], api=fake.url) == 1
    assert capsys.readouterr().err == "Job 7 hasn't finished, so it has no log yet.\n"
