"""Each app gets one line, and the line says what GitHub shows."""

import json
from typing import Any

import app_status
import pytest
from goblin.state.steps import STEP_NAMES
from goblin.status.report import THEIR_PART

from tests.github.fake import Answer, FakeGitHub, set_pages
from tests.state.apps import DECIDED, IDEA, INTERVIEWED, SCOPED
from tests.status.apps import DESIGNED, DONE, LAUNCHED, OPEN, App, put_app, sign_in

SALON = "o/salon"
QUIET = "Nothing is open. The main branch passes its checks."


def answer_to(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    """Ask how the apps are."""
    assert app_status.main(["show"], api=fake.url) == 0
    answer: dict[str, Any] = json.loads(capsys.readouterr().out)
    return answer


def show(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> list[Any]:
    """Ask how the apps are when each can be read, and return what's said."""
    answer = answer_to(fake, capsys)
    assert answer["unreadable"] == []
    apps: list[Any] = answer["apps"]
    return apps


def show_one(fake: FakeGitHub, capsys: pytest.CaptureFixture[str], app: App) -> Any:
    """Ask about one app."""
    sign_in(fake, SALON)
    put_app(fake, SALON, app)
    (answer,) = show(fake, capsys)
    return answer


def labeled(name: str) -> dict[str, Any]:
    """Make an open issue with a label."""
    return OPEN | {"labels": [{"name": name}]}


def test_the_most_urgent_app_comes_first(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A red main branch, then stuck work, then a question, then the rest."""
    five = {
        "o/bakery": App(LAUNCHED, (DONE,)),
        "o/choir": App(SCOPED, (DONE, OPEN, OPEN), ({"number": 9},)),
        "o/garden": App({"IDEA.md": IDEA}),
        "o/library": App(SCOPED, (labeled("blocked"), OPEN)),
        "o/salon": App(LAUNCHED, (DONE,), checks=("success", "failure")),
    }
    sign_in(fake, *five)
    for repo, app in five.items():
        put_app(fake, repo, app)

    assert [app["line"] for app in show(fake, capsys)] == [
        "o/salon: Use. Nothing is open. The main branch fails its checks. "
        "Nothing waits on you.",
        "o/library: Build. Open: 2 issues. The main branch passes its checks. "
        "Waits on you: issue #1, put aside until you decide.",
        f"o/garden: Interview. {QUIET} Waits on you: your answers.",
        f"o/bakery: Use. {QUIET} Nothing waits on you.",
        "o/choir: Build. Open: 2 issues and 1 pull request. "
        "The main branch passes its checks. Nothing waits on you.",
    ]


def test_the_facts_come_beside_the_line(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A page can show the same thing without taking the line apart."""
    answer = show_one(
        fake,
        capsys,
        App(SCOPED, (labeled("Blocked"), labeled("needs-owner"), labeled("blocked"))),
    )

    del answer["line"]
    assert answer == {
        "repo": SALON,
        "number": 8,
        "step": "Build",
        "paused": False,
        "open": {"issues": 3, "pulls": 0},
        "stuck": [1, 3],
        "main": "passed",
        "waits_on_you": ["issues #1, #3, put aside until you decide"],
    }


@pytest.mark.parametrize(
    "app, step, waits",
    [
        (App(), "Idea", ["what you want to build"]),
        (App({"IDEA.md": INTERVIEWED}), "Decide", ["your picks on the decision sheet"]),
        (App(DECIDED), "Spec", []),
        (App(SCOPED), "Epic", ["a yes to the list of issues"]),
        (App(SCOPED, (DONE,)), "Look", ["your picks for the design"]),
        (App(DESIGNED, (DONE,)), "Launch", ["a try on your phone, then a yes"]),
        (App(LAUNCHED, (DONE,)), "Use", []),
    ],
)
def test_a_step_that_ends_with_a_yes_waits_on_the_person(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    app: App,
    step: str,
    waits: list[str],
) -> None:
    """The other steps are the goblin's own work."""
    answer = show_one(fake, capsys, app)

    assert (answer["step"], answer["waits_on_you"]) == (step, waits)


def test_only_the_goblins_own_steps_name_no_part() -> None:
    """A new step has to say what the person does in it."""
    assert STEP_NAMES - set(THEIR_PART) == {"Spec", "Build", "Use"}


def test_an_app_can_wait_on_the_person_twice(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The step comes first. Here the goblin put an issue aside during a rescue."""
    sign_in(fake, SALON)
    put_app(fake, SALON, App({}, (labeled("blocked"),)))
    code = {"path": "app.py", "type": "blob", "sha": "ab"}
    fake.on("GET", f"/repos/{SALON}/git/trees/HEAD", Answer(body={"tree": [code]}))

    (answer,) = show(fake, capsys)

    assert answer["line"].endswith(
        "Waits on you: a yes before anything in it changes; "
        "issue #1, put aside until you decide."
    )


def test_an_epic_is_not_counted_beside_its_own_issues(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub knows some groups, and others are a list in the text."""
    issues = (
        OPEN | {"sub_issues_summary": {"total": 2}},
        OPEN | {"body": "- [ ] #3\n- [ ] #4"},
        OPEN | {"sub_issues_summary": {"total": 0}, "body": None},
    )

    answer = show_one(fake, capsys, App(SCOPED, issues))

    assert answer["open"] == {"issues": 1, "pulls": 0}


def test_what_a_stranger_opens_is_not_counted(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Anyone can open an issue or a pull request in a public repo."""
    stranger = {"author_association": "NONE"}
    app = App(
        LAUNCHED,
        (DONE, labeled("blocked") | stranger),
        ({"number": 7} | stranger,),
    )

    answer = show_one(fake, capsys, app)

    assert answer["line"] == f"o/salon: Use. {QUIET} Nothing waits on you."


def test_a_check_that_has_not_finished_is_not_a_pass(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody knows yet."""
    sign_in(fake, SALON)
    put_app(fake, SALON, App(LAUNCHED, (DONE,)))
    running = {"id": 1, "name": "CI", "status": "in_progress", "conclusion": None}
    runs = [running | {"html_url": "", "app": None}]
    path = f"/repos/{SALON}/commits/HEAD/check-runs"
    set_pages(fake, path, runs, inside="check_runs")

    assert (
        "The main branch's checks are still running." in show(fake, capsys)[0]["line"]
    )


def test_an_app_without_checks_is_never_called_healthy(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing failed, because nothing ran."""
    answer = show_one(fake, capsys, App(LAUNCHED, (DONE,), checks=()))

    assert "No check has run on the main branch." in answer["line"]


@pytest.mark.parametrize("status", [409, 422])
def test_a_repo_with_nothing_in_it_is_at_the_first_step(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    """It has no commit, so there's nothing to check."""
    sign_in(fake, SALON)
    put_app(fake, SALON, App())
    empty = Answer(409, {"message": "Git Repository is empty."})
    fake.on("GET", f"/repos/{SALON}/commits?per_page=1", empty)
    path = f"/repos/{SALON}/commits/HEAD/check-runs?per_page=100&page=1"
    fake.on("GET", path, Answer(status, {"message": "No commit found"}))

    (answer,) = show(fake, capsys)

    assert (answer["step"], answer["main"]) == ("Idea", "none")


def test_an_app_that_cannot_be_read_is_named_before_the_others(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The answer opens with how many were read and which one wasn't."""
    readable = ("o/bakery", "o/choir", "o/garden", "o/library")
    sign_in(fake, SALON, *readable)
    for repo in readable:
        put_app(fake, repo, App(LAUNCHED, (DONE,)))
    fake.on("GET", f"/repos/{SALON}", Answer(403, {"message": "Not for you"}))

    answer = answer_to(fake, capsys)

    assert next(iter(answer.values())) == "4 apps read, 1 not: o/salon."
    assert [app["repo"] for app in answer["apps"]] == [*readable]
    (unread,) = answer["unreadable"]
    assert unread["line"] == (
        "o/salon: couldn't be read, so its state is unknown. "
        "It doesn't exist, or this session has no access to it."
    )
    assert "403: Not for you" in unread["why"]


@pytest.mark.parametrize(
    "path",
    [
        "/issues?state=all&sort=created&direction=asc&per_page=100&page=2",
        "/pulls?state=open&per_page=100&page=1",
        "/commits/HEAD/statuses?per_page=100&page=1",
    ],
)
def test_an_app_that_is_only_half_read_has_no_state(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], path: str
) -> None:
    """The part that's missing could be the part that's broken."""
    sign_in(fake, SALON)
    put_app(fake, SALON, App(LAUNCHED, (DONE,)))
    fake.on("GET", f"/repos/{SALON}{path}", Answer(502, {"message": "Bad"}))

    answer = answer_to(fake, capsys)

    assert (answer["summary"], answer["apps"]) == ("No app read, 1 not: o/salon.", [])
    (unread,) = answer["unreadable"]
    assert unread["line"].endswith("GitHub didn't give a full answer.")
    assert "502: Bad" in unread["why"]


@pytest.mark.parametrize(
    "listed, summary",
    [
        ((), "There's no app on the list yet."),
        (("o/salon",), "1 app read."),
        (("o/salon", "o/choir"), "2 apps read."),
    ],
)
def test_the_summary_counts_what_was_read(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    listed: tuple[str, ...],
    summary: str,
) -> None:
    """With nothing missing, nothing more is said."""
    sign_in(fake, *listed)
    for repo in listed:
        put_app(fake, repo, App())

    assert answer_to(fake, capsys)["summary"] == summary


def test_a_list_that_cannot_be_read_stops_the_answer(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without it, nobody knows which apps there are."""
    fake.on("GET", "/user", Answer(body={"login": "o"}))

    assert app_status.main(["show"], api=fake.url) == 3
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Can't reach o/app-goblin-apps" in captured.err
