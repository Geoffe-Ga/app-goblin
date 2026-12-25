"""The next issue is open, agreed to, and waits for nothing."""

import json
from pathlib import Path
from typing import Any

import next_issue
import pytest
from goblin.epic.ready import BLOCKED
from goblin.status.report import STUCK

from tests.epic.conftest import file
from tests.epic.fake_repo import FakeRepo
from tests.github.fake import FakeGitHub

BOT = {"author_association": "NONE", "user": {"login": "app[bot]", "type": "Bot"}}
PAUSE = "<!-- goblin:paused -->\nNothing new."

Printed = pytest.CaptureFixture[str]


@pytest.fixture(name="filed")
def make_filed(app: Path, repo: FakeRepo, capsys: Printed) -> FakeRepo:
    """File the plan: epic 1 with issues 2 and 3, and epic 4 with issue 5."""
    assert file(app, repo) == 0
    capsys.readouterr()
    return repo


def ask(repo: FakeRepo, capsys: Printed, *options: str) -> dict[str, Any]:
    """Ask for the next issue."""
    assert next_issue.main(["o/r", *options], api=repo.fake.url) == 0
    answer: dict[str, Any] = json.loads(capsys.readouterr().out)
    return answer


def close(repo: FakeRepo, number: int, reason: str = "completed") -> None:
    """Close an issue."""
    repo.issues[number - 1] |= {"state": "closed", "state_reason": reason}


def block(repo: FakeRepo, number: int) -> None:
    """Put an issue aside, the way a thread does after three failed tries."""
    repo.issues[number - 1]["labels"].append({"name": "Blocked"})


def test_finds_the_first_issue_that_was_filed(filed: FakeRepo, capsys: Printed) -> None:
    """It's the skeleton, and never the epic itself."""
    assert ask(filed, capsys) == {
        "next": 2,
        "url": "https://github.com/o/r/issues/2",
        "epic": 1,
        "skipped": [],
        "not_agreed": [],
        "why": "It's the first open one, and it waits for nothing.",
    }


def test_goes_through_the_plan_in_order(filed: FakeRepo, capsys: Printed) -> None:
    """One is next only once the ones it waits for are closed."""
    found = []
    while (answer := ask(filed, capsys))["next"]:
        found.append((answer["epic"], answer["next"]))
        close(filed, answer["next"])

    assert found == [(1, 2), (1, 3), (4, 5)]
    assert answer["why"] == "No issue here is open."
    assert answer["skipped"] == []


def test_a_blocked_issue_is_skipped_with_a_reason(
    filed: FakeRepo, capsys: Printed
) -> None:
    """What waits for it is skipped too, and the rest goes on."""
    close(filed, 2)
    block(filed, 3)
    filed.issues[4]["body"] = filed.issues[4]["body"].replace("#2, #3", "#2")
    answer = ask(filed, capsys)
    assert (answer["next"], answer["epic"]) == (5, 4)
    assert answer["skipped"] == [{"issue": 3, "why": "It's marked blocked."}]

    filed.issues[4]["body"] = filed.issues[4]["body"].replace("** #2", "** #2, #3")
    answer = ask(filed, capsys)
    assert answer["next"] is answer["url"] is answer["epic"] is None
    assert answer["why"] == "Every open issue here is blocked or waits for another one."
    assert answer["skipped"][1] == {"issue": 5, "why": "It waits for #3."}


def test_the_label_is_the_one_that_the_status_reads() -> None:
    """Otherwise an app could look stuck and still get its next issue."""
    assert BLOCKED == STUCK


def test_every_issue_it_waits_for_is_named(filed: FakeRepo, capsys: Printed) -> None:
    """The person sees what holds it up."""
    block(filed, 2)

    assert ask(filed, capsys)["skipped"] == [
        {"issue": 2, "why": "It's marked blocked."},
        {"issue": 3, "why": "It waits for #2."},
        {"issue": 5, "why": "It waits for #2 and #3."},
    ]


@pytest.mark.parametrize("reason", ["not_planned", "duplicate"])
def test_an_issue_that_waits_for_a_dropped_one_asks_the_person(
    filed: FakeRepo, capsys: Printed, reason: str
) -> None:
    """What it needs was never built, so closed doesn't mean done."""
    close(filed, 2, reason)

    skipped = ask(filed, capsys)["skipped"]
    assert skipped[0]["issue"] == 3
    assert skipped[0]["why"].startswith("It waits for #2, which was dropped or")


def test_one_by_a_stranger_is_never_picked(filed: FakeRepo, capsys: Printed) -> None:
    """Neither the right labels, a copied line nor a place in an epic helps."""
    body = filed.issues[1]["body"]
    labels = [{"name": "agent-ready"}]
    filed.add(body, author_association="NONE", labels=labels)
    filed.add("A finding that waits for a yes.", **BOT)
    filed.children[1].insert(0, 6)
    for number in (2, 3, 5):
        close(filed, number)

    answer = ask(filed, capsys)
    assert (answer["next"], answer["not_agreed"]) == (None, [6, 7])
    assert answer["why"] == "No issue here is open."


def test_an_issue_of_their_own_comes_after_the_epics(
    filed: FakeRepo, capsys: Printed
) -> None:
    """The person wrote it, so it's agreed work."""
    filed.add("Make the button bigger. See also:\n\n- **Must be merged first:** #2")
    assert ask(filed, capsys)["next"] == 2
    for number in (2, 3, 5):
        close(filed, number)

    answer = ask(filed, capsys)
    assert (answer["next"], answer["epic"]) == (6, None)


def test_one_epic_can_be_asked_for(filed: FakeRepo, capsys: Printed) -> None:
    """A thread works on one epic, and stops when that one is finished."""
    assert ask(filed, capsys, "--epic", "4")["skipped"] == [
        {"issue": 5, "why": "It waits for #2 and #3."}
    ]
    close(filed, 2)
    close(filed, 3)
    assert ask(filed, capsys, "--epic", "4")["next"] == 5
    assert ask(filed, capsys, "--epic", "1")["why"] == "No issue here is open."


def test_an_issue_in_two_nested_epics_is_named_once(
    filed: FakeRepo, capsys: Printed
) -> None:
    """The one right around it is the epic that's named."""
    filed.add("- [ ] #4\n- [ ] #5")
    assert ask(filed, capsys, "--epic", "6")["skipped"] == [
        {"issue": 5, "why": "It waits for #2 and #3."}
    ]
    close(filed, 2)
    close(filed, 3)
    assert ask(filed, capsys, "--epic", "6")["epic"] == 4


@pytest.mark.parametrize("number", ["2", "9"])
def test_a_number_that_isnt_an_epic_is_refused(
    filed: FakeRepo, capsys: Printed, number: str
) -> None:
    """An empty answer would read as a finished epic."""
    assert next_issue.main(["o/r", "--epic", number], api=filed.fake.url) == 1
    assert f"#{number} isn't an open epic" in capsys.readouterr().err


def test_a_paused_app_gets_no_next_issue(filed: FakeRepo, capsys: Printed) -> None:
    """The person stopped it, so nothing new starts."""
    filed.add(PAUSE, labels=[{"name": "paused"}])
    answer = ask(filed, capsys)
    assert answer["next"] is None
    assert answer["why"] == "The app is paused, so nothing new starts."

    filed.issues[5]["author_association"] = "NONE"
    assert ask(filed, capsys)["next"] == 2


def test_it_says_what_it_couldnt_read(
    filed: FakeRepo, capsys: Printed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A repo out of reach isn't one with nothing to do."""
    monkeypatch.setattr(filed.fake, "answer", FakeGitHub(filed.fake.url).answer)
    assert next_issue.main(["o/r"], api=filed.fake.url) == 3
    captured = capsys.readouterr()
    assert (captured.out, "Can't reach o/r" in captured.err) == ("", True)

    monkeypatch.delenv("GH_TOKEN")
    assert next_issue.main(["o/r"], api=filed.fake.url) == 1
    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"
