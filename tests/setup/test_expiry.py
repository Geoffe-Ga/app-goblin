"""A token that ends without a word stops every review on the same day."""

import json
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest
import token_date
import where_was_i
from goblin.setup.expiry import RENEW, UNKNOWN, warn

from tests.github.fake import Answer, FakeGitHub, running
from tests.state.apps import put_file_on_github, put_on_github

TODAY = date(2027, 6, 15)
COMMIT = "ab" * 20
WORKFLOW = "/repos/o/r/actions/workflows/claude-review.yml"
RUN_URL = "https://github.com/o/r/actions/runs/12"


@pytest.fixture(name="fake")
def app_on_github(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    """Pretend to be a repo that holds an app and no reviewer."""
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.setenv(name, "*")
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    with running() as fake:
        put_on_github(fake, {})
        yield fake


def connect(fake: FakeGitHub) -> None:
    """Pretend that the reviewer has given a verdict."""
    run = {
        "id": 12,
        "display_title": f"Review of {COMMIT}",
        "status": "completed",
        "conclusion": "success",
        "html_url": RUN_URL,
        "run_started_at": "2027-01-01T00:01:00Z",
    }
    status = {
        "context": "Claude review",
        "description": "Looks good",
        "target_url": RUN_URL,
        "created_at": "2027-01-01T00:02:00Z",
    }
    statuses = f"/repos/o/r/commits/{COMMIT}/statuses?per_page=100"
    fake.on("GET", WORKFLOW, Answer(body={"state": "active"}))
    runs = Answer(body={"workflow_runs": [run]})
    fake.on("GET", f"{WORKFLOW}/runs?per_page=100", runs)
    fake.on("GET", statuses, Answer(body=[status]))


def resume(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> str | None:
    """Come back to the app, and return the note that's passed on."""
    assert where_was_i.main(["--repo", "o/r"], fake.url, TODAY) == 0
    note: str | None = json.loads(capsys.readouterr().out)["note"]
    return note


def made(days_ago: int) -> str:
    """Return the file for a token that was made this many days ago."""
    return json.dumps({"made": (TODAY - timedelta(days=days_ago)).isoformat()})


def test_a_token_made_340_days_ago_brings_up_a_warning(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says the day, how long that is, and what to do."""
    put_file_on_github(fake, "token.json", made(340))

    assert resume(fake, capsys) == (
        f"The review token runs out on 2027-07-10, in 25 days. {RENEW}"
    )


@pytest.mark.parametrize(
    "days_ago, said",
    [
        (0, None),
        (334, None),
        (335, "in 30 days"),
        (364, "in 1 day."),
        (365, "ran out on 2027-06-15"),
        (400, "ran out on 2027-05-11"),
        (-1, "Nobody knows"),
    ],
)
def test_the_warning_starts_a_month_before(days_ago: int, said: str | None) -> None:
    """Earlier is noise, and a day that hasn't come yet says nothing."""
    warning = warn(TODAY - timedelta(days=days_ago), TODAY)

    if said is None:
        assert warning is None
    else:
        assert said in str(warning)


@pytest.mark.parametrize(
    "text", [None, "", "{", "[]", "{}", '{"made": 5}', '{"made": "last spring"}']
)
def test_an_unknown_day_is_reported_as_unknown(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str | None
) -> None:
    """A guess would be worse, and nothing from the file is repeated."""
    connect(fake)
    if text is not None:
        put_file_on_github(fake, "token.json", text)

    assert resume(fake, capsys) == UNKNOWN


@pytest.mark.parametrize("refusal", [None, Answer(403, {"message": "Forbidden"})])
def test_without_a_reviewer_there_is_nothing_to_say(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], refusal: Answer | None
) -> None:
    """Nobody has made a token yet, or this key can't see whether they did."""
    if refusal:
        fake.on("GET", WORKFLOW, refusal)

    assert resume(fake, capsys) is None


@pytest.mark.parametrize(
    "path", [WORKFLOW, "/repos/o/r/contents/docs/goblin/token.json"]
)
@pytest.mark.parametrize(
    "refusal",
    [
        Answer(500, {"message": "Server Error"}),
        Answer(403, {"message": "API rate limit exceeded"}),
    ],
)
def test_a_github_that_is_down_or_busy_is_reported(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], path: str, refusal: Answer
) -> None:
    """Silence would read as a token that's fine."""
    fake.on("GET", path, refusal)

    assert where_was_i.main(["--repo", "o/r"], fake.url, TODAY) == 1
    assert refusal.body["message"] in capsys.readouterr().err


def test_the_warning_joins_a_note_that_is_already_there(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Neither one hides the other."""
    put_file_on_github(fake, "state.json", "{")
    put_file_on_github(fake, "token.json", made(340))

    note = str(resume(fake, capsys))
    assert note.startswith("state.json can't be read")
    assert note.endswith(RENEW)


def write(app: Path, *more: str) -> int:
    """Write down a day in this app."""
    return token_date.main(["--folder", str(app), *more], TODAY)


@pytest.mark.parametrize(
    "more, day", [((), "2027-06-15"), (("--made", "2027-03-01"), "2027-03-01")]
)
def test_the_day_is_written_into_the_repo(
    tmp_path: Path, more: tuple[str, ...], day: str
) -> None:
    """Today is the usual answer. An app that no goblin planned has no folder yet."""
    (tmp_path / ".git").mkdir()

    assert write(tmp_path, *more) == 0

    held = (tmp_path / "docs/goblin/token.json").read_text(encoding="utf-8")
    assert held == f'{{"made": "{day}"}}\n'


@pytest.mark.parametrize("day", ["2027-06-16", "2026-06-15"])
def test_a_day_that_cannot_be_right_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], day: str
) -> None:
    """A slip in the year would hide the warning, or bring it at once."""
    (tmp_path / ".git").mkdir()

    assert write(tmp_path, "--made", day) == 1
    assert "can't be right" in capsys.readouterr().err
    assert not (tmp_path / "docs/goblin/token.json").exists()


def test_a_folder_that_is_not_the_app_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file in the wrong place would never be read."""
    assert write(tmp_path) == 1
    assert "isn't a clone of a repo" in capsys.readouterr().err


def test_a_token_in_place_of_a_day_is_not_repeated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Somebody may paste the wrong thing, and the answer lands in the chat."""
    with pytest.raises(SystemExit):
        write(tmp_path, "--made", "a-made-up-secret")

    assert "a-made-up-secret" not in capsys.readouterr().err
