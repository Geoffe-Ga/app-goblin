"""The person hears one step at a time, and only after the one before is proven."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import setup_status

from tests.github.fake import Answer, FakeGitHub, running, set_pages

SKILL = (
    Path(__file__).parents[2] / "plugin" / "skills" / "first-time-setup" / "SKILL.md"
)
INSTALLED = "/user/installations"
REVIEW = "/repos/o/r/actions/workflows/claude-review.yml"
COMMIT = "ab" * 20
REFUSED = Answer(403, {"message": "Forbidden"})


@pytest.fixture(name="fake")
def new_account(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    """Pretend to be GitHub for somebody who has an account and nothing else."""
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with running() as fake:
        fake.on("GET", "/user", Answer(body={"login": "sam"}))
        install(fake)
        yield fake


def install(fake: FakeGitHub, *apps: dict[str, Any]) -> None:
    """Pretend that these apps are installed on the person's account."""
    listed = [{"id": number} | app for number, app in enumerate(apps)]
    set_pages(fake, INSTALLED, listed, inside="installations")


def hide_apps(fake: FakeGitHub) -> None:
    """Pretend to be Duet, which doesn't let a session list the apps."""
    fake.on("GET", f"{INSTALLED}?per_page=100&page=1", REFUSED)


def add_repo(fake: FakeGitHub, *, private: bool = True, push: bool = True) -> None:
    """Pretend that Claude can reach a repo with no pull requests."""
    facts = {"full_name": "o/r", "private": private, "permissions": {"push": push}}
    fake.on("GET", "/repos/o/r", Answer(body=facts))
    add_pulls(fake)


def add_pulls(fake: FakeGitHub, *pulls: dict[str, Any]) -> None:
    """Pretend that the repo has these pull requests."""
    set_pages(fake, "/repos/o/r/pulls", list(pulls), query="state=all&")


def pull(number: int, **changes: Any) -> dict[str, Any]:
    """Make up an open pull request from the repo's owner."""
    return {
        "id": 700 + number,
        "number": number,
        "state": "open",
        "merged_at": None,
        "html_url": f"https://github.com/o/r/pull/{number}",
        "user": {"type": "User"},
        "author_association": "OWNER",
    } | changes


def merged(number: int, **changes: Any) -> dict[str, Any]:
    """Make up a merged pull request."""
    done = {"state": "closed", "merged_at": "2026-01-01T00:00:00Z"}
    return pull(number, **(done | changes))


def ask(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], *command: str
) -> dict[str, Any]:
    """Run the script and return its answer."""
    code = setup_status.main(list(command), api=fake.url)
    captured = capsys.readouterr()
    assert (code, captured.err) == (0, "")
    answer: dict[str, Any] = json.loads(captured.out)
    return answer


def names(answer: dict[str, Any]) -> list[str]:
    """Return the names of the steps that were proven."""
    return [each["step"] for each in answer["proven"]]


def test_with_only_an_account_the_next_step_is_the_app_and_nothing_after_it(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A newcomer who sees seven steps at once stops at the first."""
    answer = ask(fake, capsys)

    assert names(answer) == ["Claude plan", "GitHub account"]
    assert answer["step"] == "Claude GitHub App"
    assert "https://github.com/apps/claude/installations/new" in answer["next"]
    said = json.dumps(answer).lower()
    later = ("pull request", "token", "railway")
    assert [word for word in later if word in said] == []


def test_outside_claude_the_first_step_is_the_plan(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A script that somebody ran by hand proves nothing about their plan."""
    monkeypatch.delenv("CLAUDECODE")

    answer = ask(fake, capsys)

    assert (answer["proven"], answer["step"]) == ([], "Claude plan")
    assert not fake.received


def test_the_plan_check_says_only_what_it_saw(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Running code shows that code can run, and not which plan is paid for."""
    [plan, *_] = ask(fake, capsys)["proven"]

    assert "can run code" in plan["proof"]
    assert "plan" not in plan["proof"]


def test_without_a_key_the_step_is_the_account(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nobody has connected GitHub to Claude yet."""
    monkeypatch.delenv("GH_TOKEN")

    answer = ask(fake, capsys)

    assert (names(answer), answer["step"]) == (["Claude plan"], "GitHub account")
    assert "isn't connected to GitHub" in answer["why"]
    assert not fake.received


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_key_that_belongs_to_nobody_is_no_account(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    """GitHub's own reason is passed on, because there are several."""
    fake.on("GET", "/user", Answer(status, {"message": "No linked account"}))

    answer = ask(fake, capsys)

    assert answer["step"] == "GitHub account"
    assert "No linked account" in answer["why"]


@pytest.mark.parametrize(
    "refusal",
    [
        Answer(403, {"message": "API rate limit exceeded for user ID 1."}),
        Answer(500, {"message": "Server Error"}),
    ],
)
def test_a_github_that_is_busy_or_down_says_nothing_about_a_step(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], refusal: Answer
) -> None:
    """Telling someone to make an account they have would send them in circles."""
    fake.on("GET", "/user", refusal)

    assert setup_status.main([], api=fake.url) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert refusal.body["message"] in captured.err


@pytest.mark.parametrize(
    "app",
    [
        {"app_slug": "claude-lookalike", "suspended_at": None},
        {"app_slug": "claude", "suspended_at": "2026-01-01T00:00:00Z"},
    ],
)
def test_another_app_or_a_paused_one_does_not_count(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], app: dict[str, Any]
) -> None:
    """Only Claude's own app, switched on, can reach a repo."""
    install(fake, app)

    assert ask(fake, capsys)["step"] == "Claude GitHub App"


def test_with_the_app_the_next_step_is_a_repo(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub lists the app, which proves it."""
    install(fake, {"app_slug": "claude", "suspended_at": None})

    answer = ask(fake, capsys)

    assert (names(answer)[-1], answer["step"]) == ("Claude GitHub App", "Repo")
    assert answer["next"].startswith("Show what it costs and what a public repo")


def test_where_apps_cannot_be_listed_a_private_repo_proves_both(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """In Duet, reaching a private repo is the only sign of the app there is."""
    hide_apps(fake)

    without = ask(fake, capsys)
    assert without["step"] == "Claude GitHub App"
    assert "can't see which apps" in without["why"]
    assert "--repo" in without["next"]
    assert "On an account with no repos" in without["next"]

    add_repo(fake)
    answer = ask(fake, capsys, "--repo", "o/r")
    assert names(answer)[2:] == ["Claude GitHub App", "Repo"]
    assert answer["step"] == "First pull request"


def test_a_public_repo_never_counts_as_proof_of_the_app(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Anybody can read one. The person isn't held up, but nothing is claimed."""
    hide_apps(fake)
    add_repo(fake, private=False)

    answer = ask(fake, capsys, "--repo", "o/r")
    assert names(answer)[2:] == ["Repo"]
    assert "Claude GitHub App" in answer["next"]

    install(fake)
    assert ask(fake, capsys, "--repo", "o/r")["step"] == "Claude GitHub App"


def test_a_repo_out_of_reach_is_not_blamed_on_a_missing_repo(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It can be a wrong name or an app that wasn't given this repo."""
    hide_apps(fake)
    hidden = ask(fake, capsys, "--repo", "o/r")
    assert hidden["step"] == "Claude GitHub App"
    assert "Can't reach o/r" in hidden["why"]
    assert hidden["next"].endswith("choose this repo for it.")

    install(fake, {"app_slug": "claude", "suspended_at": None})
    seen = ask(fake, capsys, "--repo", "o/r")
    assert seen["step"] == "Repo"
    assert "Can't reach o/r" in seen["why"]


def test_a_repo_that_the_person_can_only_read_is_not_theirs_to_build_in(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every later step changes something in it."""
    install(fake, {"app_slug": "claude", "suspended_at": None})
    add_repo(fake, push=False)

    answer = ask(fake, capsys, "--repo", "o/r")

    assert answer["step"] == "Repo"
    assert "can't change it" in answer["why"]


def test_an_open_pull_request_waits_for_the_person(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The oldest of the team's own is named, and it's theirs to merge."""
    add_repo(fake)
    add_pulls(fake, pull(9), pull(4), pull(2, state="closed"))

    answer = ask(fake, capsys, "--repo", "o/r")

    assert answer["step"] == "First pull request"
    assert "https://github.com/o/r/pull/4" in answer["next"]
    assert "Merge" in answer["next"]


@pytest.mark.parametrize(
    ("made", "waits"), [([], False), ([pull(3)], True), ([merged(3)], False)]
)
def test_an_open_pull_request_is_marked_as_one(
    fake: FakeGitHub, made: list[dict[str, Any]], waits: bool
) -> None:
    """Repo setup goes by the mark, and never by the words beside it."""
    add_repo(fake)
    add_pulls(fake, *made)
    place = setup_status.Place("not-a-real-key", fake.url, "o/r", True)

    assert setup_status.check_first_pull(place).waits is waits


def test_nobody_is_told_to_merge_what_a_stranger_sent(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Anyone can open a pull request on a public repo."""
    add_repo(fake)
    add_pulls(fake, pull(3, author_association="NONE"))

    answer = ask(fake, capsys, "--repo", "o/r")

    assert answer["step"] == "First pull request"
    assert "pull/3" not in json.dumps(answer)


def test_after_the_first_merge_comes_the_review_token(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """What's missing there comes from the script that knows the reviewer."""
    add_repo(fake)
    add_pulls(fake, pull(7), merged(6), merged(5))

    answer = ask(fake, capsys, "--repo", "o/r")

    assert answer["proven"][-1] == {
        "step": "First pull request",
        "proof": "Pull request #5 is merged.",
    }
    assert answer["step"] == "Review token"
    assert answer["next"].startswith("Install the reviewer's files")


def test_railway_comes_last_and_is_never_called_proven(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """This script can't look at Railway, and an app that isn't live needs none."""
    add_repo(fake)
    add_pulls(fake, merged(1))
    run_url = "https://github.com/o/r/actions/runs/12"
    run = {
        "id": 12,
        "display_title": f"Review of {COMMIT}",
        "status": "completed",
        "conclusion": "success",
        "html_url": run_url,
        "run_started_at": "2026-01-01T00:01:00Z",
    }
    status = {
        "context": "Claude review",
        "description": "Looks good",
        "target_url": run_url,
        "created_at": "2026-01-01T00:02:00Z",
    }
    runs = f"{REVIEW}/runs?per_page=100"
    statuses = f"/repos/o/r/commits/{COMMIT}/statuses?per_page=100"
    fake.on("GET", REVIEW, Answer(body={"state": "active"}))
    fake.on("GET", runs, Answer(body={"workflow_runs": [run]}))
    fake.on("GET", statuses, Answer(body=[status]))

    answer = ask(fake, capsys, "--repo", "o/r")

    assert names(answer) == [name for name, _ in setup_status.CHECKS]
    assert answer["step"] == "Railway"
    assert "Nothing to do now" in answer["next"]


def test_looking_changes_nothing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Accounts, apps and repos are the person's, so the script only asks."""
    add_repo(fake)
    add_pulls(fake, merged(1))

    ask(fake, capsys, "--repo", "o/r")

    assert not fake.changes()


def test_a_wrong_name_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    """A name can't smuggle in another address."""
    with pytest.raises(SystemExit) as stopped:
        setup_status.main(["--repo", "o/r/../x"])

    assert stopped.value.code == 2
    assert "owner/name" in capsys.readouterr().err


def test_the_skill_covers_each_step_by_the_name_the_script_gives_it() -> None:
    """A step with no row would leave the person without directions."""
    text = SKILL.read_text(encoding="utf-8")
    steps = [*(name for name, _ in setup_status.CHECKS), setup_status.LAST]

    assert [step for step in steps if f"| `{step}` |" not in text] == []
    assert "scripts/setup_status.py" in text


def test_a_ready_repo_goes_on_the_list_of_apps() -> None:
    """Nothing else adds it, so "how are my apps?" would leave it out."""
    assert 'app_status.py" add OWNER/NAME' in SKILL.read_text(encoding="utf-8")


def test_making_the_repo_waits_for_a_yes_and_teaches_one_idea() -> None:
    """It's a stop like the others, by the name the approvals use."""
    text = SKILL.read_text(encoding="utf-8")

    assert "it takes a yes in their own message" in text
    assert 'approvals.py" ask setup --folder path/to/the/app --file SETUP.md' in text
    assert 'next_idea.py" setup --folder' in text
    assert "](../../references/teaching.md)" in text
