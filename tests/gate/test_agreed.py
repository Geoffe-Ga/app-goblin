"""What the person said yes to merges, and what they weren't told about waits."""

from pathlib import Path

import pytest
from goblin.gate.decide import decide
from goblin.gate.parts import NO, YES, Answer
from goblin.gate.risk import no_risky_change

from tests.approvals.apps import MESSAGE, RISKS, approve, planning
from tests.gate.pull import PULL
from tests.gate.test_risk import file, set_change
from tests.github.fake import Answer as Reply
from tests.github.fake import FakeGitHub
from tests.state.apps import put_file_on_github

SAID_YES = PULL._replace(message=MESSAGE)
PAYS = file("app/pay.py", "+charge(card)")
SIGNS_IN = file("app/login.py", "+pass")
DELETES = file("app/old.py", "+delete(bookings)")


@pytest.fixture(name="app")
def make_app(fake: FakeGitHub, tmp_path: Path) -> Path:
    """Agree to two risky changes, and put the plan on the main branch.

    Pull request 12 closes issue 7, which is the deposit on the list.
    """
    planning(tmp_path).mkdir(parents=True)
    (planning(tmp_path) / "RISKS.md").write_text(RISKS.replace("#40", "E2.7"))
    approve(tmp_path, "epic")
    publish(fake, tmp_path)
    set_issue(fake, "<!-- goblin:E2.7 -->\nTake a deposit.")
    return tmp_path


def publish(fake: FakeGitHub, app: Path) -> None:
    """Pretend that the main branch holds every planning file."""
    for path in planning(app).iterdir():
        put_file_on_github(fake, path.name, path.read_text())


def set_issue(fake: FakeGitHub, body: str | None) -> None:
    """Answer with issue 7, which pull request 12 closes."""
    issue = {"number": 7, "state": "open", "body": body}
    fake.on("GET", "/repos/o/r/issues/7", Reply(body=issue))


def reason(answer: Answer) -> str:
    """Return why a change waits, after checking that it does."""
    assert answer.answer == NO
    return answer.reason


@pytest.mark.usefixtures("app")
def test_a_change_on_the_list_merges(fake: FakeGitHub) -> None:
    """The answer says what the person agreed to."""
    answer = no_risky_change(set_change(fake, PAYS), SAID_YES)

    assert answer == Answer(YES, "The person said yes to payments in app/pay.py.")


@pytest.mark.usefixtures("app")
def test_a_change_that_was_not_listed_waits(fake: FakeGitHub) -> None:
    """Only the part that nobody agreed to is named."""
    answer = no_risky_change(set_change(fake, PAYS, SIGNS_IN), SAID_YES)

    assert reason(answer) == (
        "This waits for the person. It touches sign-in in app/login.py. "
        "The epic's yes didn't list that for this issue."
    )


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "body",
    [
        None,
        "Take a deposit.",
        "<!-- goblin:E2.6 -->",
        "<!-- goblin:E2.9 -->\nLike <!-- goblin:E2.7 -->",
    ],
)
def test_the_same_change_in_another_issue_waits(
    fake: FakeGitHub, body: str | None
) -> None:
    """The yes was for the deposit, and not for every payment."""
    set_issue(fake, body)

    answer = no_risky_change(set_change(fake, PAYS), SAID_YES)

    assert "payments in app/pay.py" in reason(answer)


def test_an_issue_can_be_listed_by_its_number(fake: FakeGitHub, app: Path) -> None:
    """Some are on GitHub before the list is written."""
    (planning(app) / "RISKS.md").write_text(RISKS.replace("#40", "#7"))
    approve(app, "epic")
    publish(fake, app)
    set_issue(fake, None)

    assert no_risky_change(set_change(fake, PAYS), SAID_YES).answer == YES


@pytest.mark.usefixtures("app")
def test_an_issue_elsewhere_does_not_lend_its_yes(fake: FakeGitHub) -> None:
    """Issue 7 of another repo is another issue."""
    client = set_change(fake, PAYS)
    pull = fake.answers["GET", "/repos/o/r/pulls/12"].body
    fake.on("GET", "/repos/o/r/pulls/12", Reply(body=pull | {"body": "Closes a/b#7"}))

    assert "payments in app/pay.py" in reason(no_risky_change(client, SAID_YES))


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "message, why",
    [(None, "The record points to message"), ("msg_other", "another message than")],
)
def test_the_record_needs_the_message(
    fake: FakeGitHub, message: str | None, why: str
) -> None:
    """Whoever asks the gate has read the person's yes in chat."""
    pull = PULL._replace(message=message)

    assert why in reason(no_risky_change(set_change(fake, PAYS), pull))


def test_a_list_that_changed_after_the_yes_waits(fake: FakeGitHub, app: Path) -> None:
    """Adding a line to the list agrees to nothing."""
    path = planning(app) / "RISKS.md"
    path.write_text(path.read_text().replace("(payments", "(sign-in, payments"))
    publish(fake, app)

    answer = no_risky_change(set_change(fake, SIGNS_IN), SAID_YES)

    assert "RISKS.md changed after the epic yes." in reason(answer)


@pytest.mark.usefixtures("app")
def test_a_listed_deletion_merges_before_launch(fake: FakeGitHub) -> None:
    """Until then the app holds made-up data only."""
    set_issue(fake, "<!-- goblin:E2.6 -->")

    assert no_risky_change(set_change(fake, DELETES), SAID_YES).answer == YES


@pytest.mark.parametrize("sign", ["LAUNCH.md", "launch", "leaks", "refactor"])
def test_a_listed_deletion_waits_once_people_use_the_app(
    fake: FakeGitHub, app: Path, sign: str
) -> None:
    """A half-built app may have had people in it all along."""
    if sign == "LAUNCH.md":
        (planning(app) / sign).write_text("Live since Friday.")
    else:
        approve(app, sign, "RISKS.md")
    publish(fake, app)
    set_issue(fake, "<!-- goblin:E2.6 -->")

    answer = no_risky_change(set_change(fake, DELETES), SAID_YES)

    assert "deleting data in app/old.py" in reason(answer)


@pytest.mark.usefixtures("app")
def test_the_gate_passes_the_message_on(fake: FakeGitHub) -> None:
    """It reaches the rule that needs it."""
    client = set_change(fake, PAYS)

    with_yes = decide(client, "o/r", 12, message=MESSAGE)["rules"][4]
    without = decide(client, "o/r", 12)["rules"][4]

    assert (with_yes["answer"], without["answer"]) == (YES, NO)
