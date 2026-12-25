"""Five apps in five states: planning, building, blocked, live and unreadable.

The words the skill adds are recorded in tests/situations/app-status. The apps are
on GitHub, which a replay can't reach, so they're made up here.
"""

import json
from itertools import permutations
from typing import Any

import app_status
import pytest

from tests.github.fake import Answer, FakeGitHub
from tests.state.apps import DECIDED
from tests.status.apps import DONE, LAUNCHED, OPEN, App, put_app, sign_in

EPIC = OPEN | {"body": "- [x] #2\n- [ ] #3\n- [ ] #4"}
STUCK = OPEN | {"labels": [{"name": "blocked"}]}
PLANNED = LAUNCHED | {"SPEC.md": "x"}
APPS = {
    "o/planning": App(DECIDED | {"SPEC.md": "x"}),
    "o/building": App(PLANNED, (EPIC, DONE, OPEN, OPEN), ({"number": 9},)),
    "o/blocked": App(PLANNED, (EPIC, DONE, STUCK, OPEN)),
    "o/live": App(LAUNCHED, (DONE, DONE)),
}
UNREADABLE = "o/unreadable"
PASSES = "The main branch passes its checks."
# What needs the person first is at the top.
LINES = [
    f"o/blocked: Build. Open: 2 issues. {PASSES} "
    "Waits on you: issue #3, put aside until you decide.",
    f"o/planning: Scope. Nothing is open. {PASSES} "
    "Waits on you: your stops on the scope slider.",
    f"o/building: Build. Open: 2 issues and 1 pull request. {PASSES} "
    "Nothing waits on you.",
    f"o/live: Use. Nothing is open. {PASSES} Nothing waits on you.",
]


def show(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    """Ask how all the apps are."""
    assert app_status.main(["show"], api=fake.url) == 0
    answer: dict[str, Any] = json.loads(capsys.readouterr().out)
    return answer


@pytest.fixture(name="five")
def put_five_apps(fake: FakeGitHub) -> FakeGitHub:
    """Put four apps where they can be read, and one where it can't."""
    for repo, app in APPS.items():
        put_app(fake, repo, app)
    fake.on("GET", f"/repos/{UNREADABLE}", Answer(403, {"message": "No access"}))
    return fake


def test_each_of_the_five_is_right(
    five: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """One line each, and the fifth is never called quiet."""
    sign_in(five, UNREADABLE, *APPS)

    answer = show(five, capsys)

    assert answer["summary"] == "4 apps read, 1 not: o/unreadable."
    assert [app["line"] for app in answer["apps"]] == LINES
    assert [app["line"] for app in answer["unreadable"]] == [
        "o/unreadable: couldn't be read, so its state is unknown. "
        "It doesn't exist, or this session has no access to it."
    ]


def test_the_order_of_the_list_does_not_hide_what_is_urgent(
    five: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whatever was added last, the stuck app is still on top."""
    for order in permutations(APPS):
        sign_in(five, *order)

        first, second, *_ = show(five, capsys)["apps"]

        assert (first["repo"], second["repo"]) == ("o/blocked", "o/planning")


def test_a_paused_app_does_not_push_ahead(
    five: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person set it aside, so its stuck issue can wait."""
    pause = OPEN | {
        "labels": [{"name": "paused"}],
        "body": "<!-- goblin:paused -->",
    }
    put_app(five, "o/blocked", App(PLANNED, (STUCK, pause)))
    sign_in(five, "o/blocked", "o/planning")

    lines = [app["line"] for app in show(five, capsys)["apps"]]

    assert lines == [
        LINES[1],
        f"o/blocked: Build, paused. Open: 1 issue. {PASSES} Nothing waits on you.",
    ]


def test_asking_changes_nothing(
    five: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A question about the apps only reads them."""
    sign_in(five, UNREADABLE, *APPS)

    show(five, capsys)

    assert not five.changes()
