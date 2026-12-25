"""`github.py repo` tells "can't reach it" apart from "it's empty"."""

import json
import subprocess  # nosec B404 - runs this repo's own script
import sys
from pathlib import Path

import github
import pytest

from tests.github.fake import Answer, FakeGitHub

SCRIPT = Path(__file__).parents[2] / "plugin" / "scripts" / "github.py"
REPO = {
    "full_name": "o/r",
    "default_branch": "main",
    "private": True,
    # GitHub's size is hours behind, so it says 0 for a repo with files in it.
    "size": 0,
}
FIRST_COMMIT = "/repos/o/r/commits?per_page=1"


def test_a_repo_with_commits_is_not_empty(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The answer is JSON that a skill can read."""
    fake.on("GET", "/repos/o/r", Answer(body=REPO))
    fake.on("GET", FIRST_COMMIT, Answer(body=[{"sha": "ab" * 20}]))

    assert github.main(["repo", "o/r"], api=fake.url) == 0

    assert json.loads(capsys.readouterr().out) == {
        "repo": "o/r",
        "default_branch": "main",
        "private": True,
        "empty": False,
    }


def test_an_empty_repo_is_a_success(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub answers 409 to a question about commits when there are none."""
    fake.on("GET", "/repos/o/r", Answer(body=REPO))
    fake.on("GET", FIRST_COMMIT, Answer(409, {"message": "Repository is empty."}))

    assert github.main(["repo", "o/r"], api=fake.url) == 0

    assert json.loads(capsys.readouterr().out)["empty"] is True


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_repo_out_of_reach_is_named(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    """No access is never reported as an empty repo."""
    fake.on("GET", "/repos/o/r", Answer(status, {"message": "No."}))

    assert github.main(["repo", "o/r"], api=fake.url) == 3

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "Can't reach o/r: it doesn't exist, or this key has no access to it. "
        f"GitHub answered {status}: No.\n"
    )


def test_losing_access_halfway_is_not_empty(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A key that can see the repo but not its commits is out of reach too."""
    fake.on("GET", "/repos/o/r", Answer(body=REPO))
    fake.on("GET", FIRST_COMMIT, Answer(403, {"message": "No."}))

    assert github.main(["repo", "o/r"], api=fake.url) == 3
    assert capsys.readouterr().out == ""


RATE_LIMITS = [
    Answer(403, {"message": "No."}, {"X-RateLimit-Remaining": "0"}),
    Answer(403, {"message": "You have exceeded a secondary rate limit."}),
    Answer(429, {"message": "API rate limit exceeded"}),
]


@pytest.mark.parametrize("refusal", RATE_LIMITS)
@pytest.mark.parametrize("command", [["repo", "o/r"], ["issue", "read", "o/r", "7"]])
def test_a_rate_limit_is_not_blamed_on_access(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    refusal: Answer,
    command: list[str],
) -> None:
    """Waiting helps here, and asking for access wouldn't."""
    fake.on("GET", "/repos/o/r", refusal)
    fake.on("GET", "/repos/o/r/issues/7", refusal)

    assert github.main(command, api=fake.url) == 1

    said = refusal.body["message"]
    assert capsys.readouterr().err == f"GitHub answered {refusal.status}: {said}\n"


def test_a_limit_reached_while_asking_about_the_repo_changes_nothing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing issue stays a missing issue."""
    fake.on("GET", "/repos/o/r", RATE_LIMITS[0])

    assert github.main(["issue", "read", "o/r", "7"], api=fake.url) == 1
    assert capsys.readouterr().err == "GitHub answered 404: Not Found\n"


def test_an_unused_limit_does_not_hide_a_lack_of_access(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub sends the count with every answer."""
    left = {"X-RateLimit-Remaining": "4999"}
    fake.on("GET", "/repos/o/r", Answer(403, {"message": "No."}, left))

    assert github.main(["repo", "o/r"], api=fake.url) == 3
    assert "Can't reach o/r" in capsys.readouterr().err


def test_trouble_at_github_is_not_blamed_on_access(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """An outage exits 1, because asking for access wouldn't help."""
    fake.on("GET", "/repos/o/r", Answer(502, {"message": "Bad gateway"}))

    assert github.main(["repo", "o/r"], api=fake.url) == 1
    assert capsys.readouterr().err == "GitHub answered 502: Bad gateway\n"


@pytest.mark.parametrize(
    "body, missing",
    [({"full_name": "o/r"}, "default_branch"), ([], "full_name"), (None, "full_name")],
)
def test_an_answer_with_a_part_missing_is_a_failure(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], body: object, missing: str
) -> None:
    """An unexpected answer is reported, not guessed at."""
    fake.on("GET", "/repos/o/r", Answer(body=body))

    assert github.main(["repo", "o/r"], api=fake.url) == 1
    assert capsys.readouterr().err == f"GitHub answered 200: no {missing} in it\n"


@pytest.mark.parametrize(
    "name", ["r", "o/", "/r", "o/r/x", "o/r?x=1", "../r", "o/..", "o/.", "o r/x", ""]
)
def test_only_owner_slash_name_is_accepted(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """A name can't steer the request to another address."""
    with pytest.raises(SystemExit) as caught:
        github.main(["repo", name], api=fake.url)

    assert caught.value.code == 2
    assert "owner/name" in capsys.readouterr().err
    assert not fake.received


def test_the_second_key_name_works_too(
    fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GitHub Actions and Duet don't agree on the name."""
    monkeypatch.delenv("GH_TOKEN")
    monkeypatch.setenv("GITHUB_TOKEN", "the-other-key")

    github.main(["repo", "o/r"], api=fake.url)

    assert fake.received[0].headers["authorization"] == "Bearer the-other-key"


def test_no_key_is_explained(
    fake: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Without a key nothing is sent."""
    monkeypatch.delenv("GH_TOKEN")

    assert github.main(["repo", "o/r"], api=fake.url) == 1

    assert "GH_TOKEN" in capsys.readouterr().err
    assert not fake.received


def test_script_runs_from_any_folder(tmp_path: Path) -> None:
    """Skills run it from the person's project, not from the plugin."""
    result = subprocess.run(  # nosec B603 - fixed command, no outside input
        [sys.executable, str(SCRIPT), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )

    assert "repo" in result.stdout
