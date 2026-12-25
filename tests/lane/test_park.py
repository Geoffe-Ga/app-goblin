"""Work that can't go on makes room, and nothing of it is lost."""

from pathlib import Path

import pytest

from tests.gate.answers import check_run
from tests.lane.conftest import Ask
from tests.lane.fake_app import FakeApp, Pull
from tests.lane.test_open_and_merge import TEXT, options
from tests.lane.test_step import PAUSE
from tests.safety.git_repo import STRIPE

FAILED = [check_run("Tests", "failure")]


@pytest.fixture(name="tried")
def make_tried(tmp_path: Path) -> Path:
    """Write down what was tried."""
    path = tmp_path / "tried.md"
    path.write_text(
        "Blue isn't blue on a phone. Three shades failed.\n", encoding="utf-8"
    )
    return path


@pytest.fixture(name="failing")
def make_failing(filed: FakeApp) -> Pull:
    """Open one for issue 2 that failed its checks, its review and its checks."""
    pull = filed.pull(2)
    pull.checks = FAILED
    pull.push("b" * 40)
    pull.pass_checks("CHANGES_REQUESTED")
    pull.push("c" * 40)
    pull.checks = FAILED
    return pull


def labels(filed: FakeApp, issue: int) -> set[str]:
    """Return the names of an issue's labels."""
    return {label["name"] for label in filed.issues[issue - 1]["labels"]}


def test_after_three_failed_rounds_the_lane_goes_on(
    filed: FakeApp, run: Ask, failing: Pull, tried: Path
) -> None:
    """What builds on the parked issue waits too, and everything else goes on."""
    filed.issues[4]["body"] = filed.issues[4]["body"].replace("#2, #3", "nothing")
    found = run("step")
    assert (found["step"], "3 rounds failed" in found["why"]) == ("park", True)

    answer = run("park", 101, "--because", "tries", "--body-file", tried)

    assert answer == {"parked": 101, "issues": [2]}
    assert failing.sent()["draft"] is True
    assert "blocked" in labels(filed, 2)
    assert "agent-ready" in labels(filed, 2)
    (note,) = filed.said
    assert note["on"] == 2
    assert "after three failed rounds" in note["body"]
    assert "Three shades failed." in note["body"]
    after = run("step")
    assert (after["step"], after["issue"]) == ("build", 5)
    assert after["skipped"] == [
        {"issue": 2, "why": "It's marked blocked."},
        {"issue": 3, "why": "It waits for #2."},
    ]


@pytest.mark.parametrize("review", ["LGTM", "COMMENTS", None])
def test_only_rounds_that_failed_count(
    filed: FakeApp, run: Ask, tried: Path, review: str | None
) -> None:
    """A commit that was fine, or that a newer one replaced, isn't a failed try."""
    pull = filed.pull(2)
    for commit in ("b" * 40, "c" * 40):
        pull.pass_checks(review)
        pull.push(commit)
    pull.checks = FAILED
    assert run("step")["step"] == "fix"

    said = run("park", 101, "--because", "tries", "--body-file", tried, code=4)

    assert "Only 1 of 3 rounds failed" in said
    assert not filed.fake.changes()


def test_one_commit_that_fails_twice_is_one_round(filed: FakeApp, run: Ask) -> None:
    """Its checks and its review are about the same push."""
    pull = filed.pull(2)
    for commit in ("b" * 40, "c" * 40):
        pull.checks, pull.review = FAILED, "CHANGES_REQUESTED"
        pull.push(commit)
    pull.pass_checks("CHANGES_REQUESTED")
    assert run("step")["step"] == "park"

    pull.before.pop()
    assert run("step")["step"] == "fix"


def test_a_strangers_words_dont_count_as_a_round(filed: FakeApp, run: Ask) -> None:
    """Or anyone could stop the lane, or keep it trying for good."""
    pull = filed.pull(2)
    pull.pass_checks("CHANGES_REQUESTED")
    said = filed.answer_talk(101)[0]
    for number, commit in enumerate(("b" * 40, "c" * 40)):
        body = said["body"].replace(pull.commit, commit)
        stranger = {"user": {"login": "x", "type": "User"}, "body": body, "on": 101}
        filed.said.append(said | stranger | {"id": number})
    assert run("step")["step"] == "fix"


def test_a_strangers_note_doesnt_start_the_count_over(
    filed: FakeApp, run: Ask, failing: Pull
) -> None:
    """Only a note by somebody who works here does."""
    filed.say(2, "<!-- goblin:parked-abc -->")
    filed.said[0]["author_association"] = "NONE"
    assert run("step")["step"] == "park"

    filed.said[0]["author_association"] = "OWNER"
    assert run("step")["step"] == "fix"


def test_a_risky_change_makes_room_while_the_person_decides(
    filed: FakeApp, run: Ask, tried: Path
) -> None:
    """It needs no failed round."""
    pull = filed.pull(2)
    pull.patch = "+price = 0"
    pull.pass_checks()
    assert run("step")["step"] == "ask"

    run("park", 101, "--because", "person", "--body-file", tried)

    assert "until you decide" in filed.said[0]["body"]
    assert run("step")["step"] != "ask"


def test_a_thread_that_stops_halfway_can_run_it_again(
    filed: FakeApp, run: Ask, failing: Pull, tried: Path
) -> None:
    """The lane keeps pointing here until the draft is made."""
    filed.is_duet = False
    said = run("park", 101, "--because", "tries", "--body-file", tried, code=1)
    assert 'press "Convert to draft"' in said

    filed.is_duet = True
    run("park", 101, "--because", "person", "--body-file", tried)
    assert len(filed.said) == 1
    assert failing.sent()["draft"] is True


def test_going_on_starts_the_count_over(
    filed: FakeApp, run: Ask, failing: Pull, tried: Path
) -> None:
    """The person decided something, so it gets three more tries."""
    run("park", 101, "--because", "tries", "--body-file", tried)

    assert run("unpark", 2) == {"issue": 2, "pull_request": 101}
    assert "blocked" not in labels(filed, 2)
    assert "agent-ready" in labels(filed, 2)
    assert (run("step")["step"], run("step")["pull_request"]) == ("fix", 101)

    for commit in ("d" * 40, "e" * 40, "f" * 40):
        failing.push(commit)
        failing.checks = FAILED
    assert run("step")["step"] == "park"


def test_going_on_waits_for_the_one_that_is_open(filed: FakeApp, run: Ask) -> None:
    """There's never more than one."""
    filed.pull(2, draft=True)
    filed.pull(5)

    assert "Pull request #102 is open" in run("unpark", 2, code=4)
    assert not filed.fake.changes()


def test_a_paused_app_stays_paused(filed: FakeApp, run: Ask) -> None:
    """Going on is new work too."""
    filed.pull(2, draft=True)
    filed.add(**PAUSE)

    assert "The app is paused" in run("unpark", 2, code=4)


def test_nothing_to_go_on_with_is_said(filed: FakeApp, run: Ask) -> None:
    """The label alone holds no work."""
    assert "The lane put nothing aside for #2" in run("unpark", 2, code=4)


def test_a_draft_of_the_persons_own_stays_one(
    filed: FakeApp, run: Ask, tried: Path
) -> None:
    """The lane goes on with the one it put aside, and leaves theirs alone."""
    theirs = filed.pull(2, draft=True)
    assert "put nothing aside for #2" in run("unpark", 2, code=4)

    filed.pull(2)
    run("park", 102, "--because", "person", "--body-file", tried)

    assert run("unpark", 2)["pull_request"] == 102
    assert theirs.sent()["draft"] is True


def test_a_label_taken_off_by_hand_works_too(
    filed: FakeApp, run: Ask, tmp_path: Path
) -> None:
    """The person did it on GitHub, where the draft stayed a draft."""
    text = tmp_path / "text.md"
    text.write_text(TEXT, encoding="utf-8")
    pull = filed.pull(2, draft=True)

    opened = run("open", *options(text))

    assert (opened["number"], opened["draft"]) == (101, False)
    assert pull.sent()["draft"] is False


@pytest.mark.parametrize(
    "words, said",
    [(" \n", "Say what was tried"), (f"It needs {STRIPE}.", "holds a Stripe key")],
)
def test_a_note_that_says_nothing_or_too_much_isnt_posted(
    filed: FakeApp, run: Ask, tried: Path, words: str, said: str
) -> None:
    """The person reads it, and so can everyone else."""
    filed.pull(2)
    tried.write_text(words, encoding="utf-8")

    refusal = run("park", 101, "--because", "person", "--body-file", tried, code=4)

    assert (said in refusal, STRIPE in refusal) == (True, False)
    assert not filed.fake.changes()


def test_only_the_lanes_own_is_put_aside(filed: FakeApp, run: Ask, tried: Path) -> None:
    """A stranger's pull request stays as it is."""
    filed.pull(2, author_association="NONE")

    said = run("park", 101, "--because", "person", "--body-file", tried, code=4)

    assert "#101 isn't an open pull request that builds an issue." in said
