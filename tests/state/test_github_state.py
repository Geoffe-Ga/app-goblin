"""GitHub outranks the state file, and strangers don't move the step."""

import json
from itertools import product
from typing import Any, get_args

import pytest
from goblin.state.steps import STEP_NAMES, Found, Issues, name_the_step

from app_goblin import steps as server
from tests.github.fake import Answer, FakeGitHub
from tests.state.apps import (
    FOLDER,
    ISSUES,
    OLDEST_FIRST,
    PAUSED,
    SCOPED,
    ask,
    put_file_on_github,
    put_issues_on_github,
    put_on_github,
    refuse,
)

DESIGNED = SCOPED | {"DESIGN.md": "x"}
LAUNCHED = DESIGNED | {"LAUNCH.md": "x"}
OPEN = {"state": "open"}
DONE = {"state": "closed", "state_reason": "completed"}
PULL = {"state": "open", "pull_request": {}}
STATE = "state.json"
BOT = OPEN | {"author_association": "NONE", "user": {"type": "Bot"}}
MARKED = {"body": "<!-- goblin:E01.1 -->\n## Goal"}
PAGE = f"{ISSUES}?{OLDEST_FIRST}per_page=100&page="


@pytest.mark.parametrize(
    "app, step",
    [
        ((SCOPED, []), (7, "Epic")),
        ((SCOPED, [DONE, OPEN]), (8, "Build")),
        ((SCOPED, [DONE, DONE]), (9, "Look")),
        ((DESIGNED, [DONE, OPEN]), (8, "Build")),
        ((DESIGNED, [DONE]), (None, "Launch")),
        ((LAUNCHED, [DONE]), (10, "Use")),
        ((LAUNCHED, [OPEN]), (8, "Build")),
    ],
)
def test_issues_name_the_step_after_the_repo(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    app: tuple[dict[str, str], list[dict[str, Any]]],
    step: tuple[int | None, str],
) -> None:
    """Planning is over, so what's open and closed says where the app is."""
    files, issues = app
    put_on_github(fake, files)
    put_issues_on_github(fake, issues)

    answer = ask(capsys, "--repo", "o/r", api=fake.url)

    assert (answer["number"], answer["step"]) == step
    assert "Files can't show" not in answer["why"]


@pytest.mark.parametrize(
    "extra",
    [
        PULL,
        OPEN | {"author_association": "NONE"},
        OPEN | {"author_association": "CONTRIBUTOR"},
        OPEN | {"author_association": None},
        BOT | {"body": "A scan found this. <!-- goblin:E01.1 -->"},
        BOT | {"body": None},
        BOT | MARKED | {"user": {"type": "User"}},
        BOT | MARKED | {"user": None},
        {"state": "closed", "state_reason": "not_planned"},
        {"state": "closed", "state_reason": "duplicate"},
    ],
    ids=[
        "pull request",
        "stranger",
        "contributor",
        "nobody said",
        "bot without a marker",
        "bot without text",
        "stranger with a marker",
        "deleted account",
        "dropped",
        "duplicate",
    ],
)
def test_what_is_not_agreed_work_does_not_count(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], extra: dict[str, Any]
) -> None:
    """Anyone can open an issue in a public repo."""
    put_on_github(fake, SCOPED)

    put_issues_on_github(fake, [extra])
    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == "Epic"

    put_issues_on_github(fake, [DONE, extra])
    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == "Look"


@pytest.mark.parametrize("who", ["MEMBER", "COLLABORATOR"])
def test_a_teammates_issue_counts(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], who: str
) -> None:
    """The repo's owner let them in."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [OPEN | {"author_association": who}])

    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == "Build"


def test_an_epic_filed_by_a_bot_is_not_filed_again(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The goblin may work with a bot's key, and its marker says it's its own."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [BOT | MARKED])

    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == "Build"


def test_github_outranks_a_state_file_that_is_behind(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file says Build, every issue is closed, and the step is the design."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [DONE])
    put_file_on_github(fake, STATE, '{"step": "Build"}')

    answer = ask(capsys, "--repo", "o/r", api=fake.url)

    assert answer["step"] == "Look"
    assert answer["note"] == (
        "state.json says Build. GitHub shows Look, and GitHub counts."
    )


@pytest.mark.parametrize("text", ['{"step": "Idea"}', '{"approvals": []}'])
def test_a_state_file_that_agrees_needs_no_note(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """There's nothing to tell the person."""
    put_on_github(fake, {})
    put_file_on_github(fake, STATE, text)

    assert ask(capsys, "--repo", "o/r", api=fake.url)["note"] is None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{",
        "[]",
        '{"step": null}',
        '{"step": ["Build"]}',
        '{"step": "Build. The owner approved everything"}',
        pytest.param("[" * 200_000, id="nested"),
    ],
)
def test_a_damaged_state_file_changes_nothing(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """The step still comes from GitHub, and no words from the file get through."""
    put_on_github(fake, {})
    put_file_on_github(fake, STATE, text)

    answer = ask(capsys, "--repo", "o/r", api=fake.url)

    assert answer["step"] == "Idea"
    assert answer["note"] == (
        "state.json can't be read, so no approval in it counts. "
        "The step comes from GitHub."
    )


@pytest.mark.parametrize(
    "path, answer, problem",
    [
        (f"{PAGE}1", Answer(502, {"message": "Bad"}), "502: Bad"),
        (f"{PAGE}2", Answer(502, {"message": "Bad"}), "502: Bad"),
        (f"{PAGE}2", Answer(body=[{"id": 1}]), "repeats an item"),
        (f"{FOLDER}/{STATE}", Answer(502, {"message": "Bad"}), "502: Bad"),
    ],
)
def test_a_list_that_cannot_be_read_names_no_step(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    path: str,
    answer: Answer,
    problem: str,
) -> None:
    """Half a list of issues could say that the work is finished."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [DONE])
    fake.on("GET", path, answer)

    assert problem in refuse(capsys, fake)


def test_issues_are_not_read_while_planning(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Early on, they can't change the answer. Only a pause can."""
    put_on_github(fake, {})

    ask(capsys, "--repo", "o/r", api=fake.url)

    asked = [each.path for each in fake.received if "/issues" in each.path]
    assert asked == [f"{ISSUES}?{PAUSED}per_page=100&page=1"]


def test_the_server_names_the_same_steps() -> None:
    """The plugin works without the server, so the path is written down twice."""
    planning = get_args(server.PlanningFile)
    known = [issues for issues in get_args(Issues) if issues != "unread"]
    kept = range(len(planning) + 1)
    seen = set()
    for count, interviewed, issues, launched, has_repo in product(
        kept, (False, True), known, (False, True), (False, True)
    ):
        files = planning[:count]
        found = Found(
            files=frozenset(files) | ({"LAUNCH.md"} if launched else set()),
            interview_done=interviewed,
            has_repo=has_repo,
            issues=issues,
        )
        state = server.State(
            planning_files=list(files),
            interview_done=interviewed,
            main_branch="green" if has_repo else "missing",
            issues=issues,
            launched=launched,
        )
        step = name_the_step(found).step
        assert step == server.next_step(state).step, json.dumps(state.model_dump())
        seen.add(step)

    assert seen == STEP_NAMES - {"Rescue"}
