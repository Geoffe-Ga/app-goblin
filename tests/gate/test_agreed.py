"""What the person said yes to merges, and what they weren't told about waits."""

from pathlib import Path
from typing import Any

import merge_gate
import pytest
from goblin.approvals.risks import DAMAGED, read_list
from goblin.approvals.source import ApprovalError
from goblin.epic.data import KINDS, Epic, Issue, Risk
from goblin.epic.preview import NOTHING, make_list
from goblin.gate.decide import decide
from goblin.gate.parts import NO, YES, Answer
from goblin.gate.risk import PACKAGES, UNCLEAR, WORDS, no_risky_change
from goblin.github.client import GitHubError

from tests.approvals.apps import MESSAGE, approve, planning
from tests.gate.pull import PULL
from tests.gate.test_risk import file, set_change
from tests.github.fake import Answer as Reply
from tests.github.fake import FakeGitHub, issue, set_pages
from tests.state.apps import put_file_on_github

SAID_YES = PULL._replace(message=MESSAGE)
PAYS = file("app/pay.py", "+charge(card)")
SIGNS_IN = file("app/login.py", "+pass")
DELETES = file("app/old.py", "+delete(bookings)")
EVERY_ISSUE = "state=all&sort=created&direction=asc&"
LISTED = ("EPIC.md", "RISKS.md", "epic.json")
WORDS_OF_A_RISK = ("Changes <b>it</b> (a lot).", "It breaks.", "Put it back.")


def plan(risks: dict[str, tuple[str, ...]]) -> str:
    """Return RISKS.md the way the goblin writes it, for issues with these risks."""
    issues = [
        Issue(name, "t", "p", (Risk(kinds, *WORDS_OF_A_RISK),), (), (), (), (), {})
        for name, kinds in risks.items()
    ]
    pages = make_list(Path(), (Epic("E2", "t", "o", tuple(issues)),), "Salon")
    return next(text for path, text in pages.items() if path.name == "RISKS.md")


@pytest.fixture(name="app")
def make_app(fake: FakeGitHub, tmp_path: Path) -> Path:
    """Agree to a plan with two risky issues, and put it on the main branch.

    Pull request 12 closes issue 7, which is E2.7 in the plan.
    """
    planning(tmp_path).mkdir(parents=True)
    for name in LISTED:
        (planning(tmp_path) / name).write_text("The plan.")
    risks = plan({"E2.6": ("deleting data",), "E2.7": ("payments", "secrets")})
    (planning(tmp_path) / "RISKS.md").write_text(risks)
    approve(tmp_path, "epic", *LISTED)
    publish(fake, tmp_path)
    set_issue(fake, "<!-- goblin:E2.7 -->\nTake a deposit.")
    return tmp_path


def publish(fake: FakeGitHub, app: Path) -> None:
    """Pretend that the main branch holds every file of the plan."""
    for path in planning(app).iterdir():
        put_file_on_github(fake, path.name, path.read_text())


def set_issue(fake: FakeGitHub, body: str | None, *others: dict[str, Any]) -> None:
    """Answer with issue 7, which pull request 12 closes, and with any others."""
    issues = [issue(7, body=body), *others]
    set_pages(fake, "/repos/o/r/issues", issues, query=EVERY_ISSUE)


def held(fake: FakeGitHub, *files: dict[str, Any], pull: Any = SAID_YES) -> str:
    """Return why a change waits, after checking that it does."""
    answer = no_risky_change(set_change(fake, *files), pull)
    assert answer.answer == NO
    return answer.reason


@pytest.mark.usefixtures("app")
def test_a_change_on_the_list_merges(fake: FakeGitHub) -> None:
    """The answer says what the person agreed to."""
    answer = no_risky_change(set_change(fake, PAYS), SAID_YES)

    assert answer == Answer(YES, "The person said yes to this: payments in app/pay.py.")


@pytest.mark.usefixtures("app")
def test_a_change_that_was_not_listed_waits(fake: FakeGitHub) -> None:
    """Only the part that nobody agreed to is named."""
    assert held(fake, PAYS, SIGNS_IN) == (
        "This waits for the person. It touches sign-in in app/login.py. "
        "Their yes to the epic doesn't cover that in this issue."
    )


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "body",
    [
        None,
        "Take a deposit.",
        "<!-- goblin:E2.6 -->",
        "<!-- goblin:E2.9 -->\n<!-- goblin:E2.7 -->",
        "Like <!-- goblin:E2.7 -->",
    ],
)
def test_the_same_change_in_another_issue_waits(
    fake: FakeGitHub, body: str | None
) -> None:
    """The yes was for one deposit, and not for every payment."""
    set_issue(fake, body)

    assert "payments in app/pay.py" in held(fake, PAYS)


@pytest.mark.usefixtures("app")
def test_an_issue_elsewhere_does_not_lend_its_yes(fake: FakeGitHub) -> None:
    """Issue 7 of another repo is another issue."""
    elsewhere = SAID_YES._replace(text="Closes a/b#7")

    assert "payments in app/pay.py" in held(fake, PAYS, pull=elsewhere)


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("state", ["open", "closed"])
def test_a_copied_line_lends_no_yes(fake: FakeGitHub, state: str) -> None:
    """Issue 5 is the one they agreed to. Its yes can't be used a second time."""
    marked = "<!-- goblin:E2.7 -->"
    set_issue(fake, marked, issue(5, body=marked, state=state))

    assert "doesn't cover that in this issue" in held(fake, PAYS)


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "other",
    [
        issue(5, body="<!-- goblin:E2.7 -->", author_association="NONE"),
        issue(9, body="<!-- goblin:E2.7 -->"),
        issue(5, body="<!-- goblin:E2.6 -->\n<!-- goblin:E2.7 -->"),
    ],
)
def test_another_issue_does_not_take_the_yes_away(
    fake: FakeGitHub, other: dict[str, Any]
) -> None:
    """Not one by a stranger, nor a later copy, nor one that stands for another ID."""
    set_issue(fake, "<!-- goblin:E2.7 -->", other)

    assert no_risky_change(set_change(fake, PAYS), SAID_YES).answer == YES


@pytest.mark.usefixtures("app")
def test_many_issues_cost_one_look(fake: FakeGitHub) -> None:
    """The issues are read as one list, however many the pull request closes."""
    closes = " ".join(f"Closes #{number}." for number in range(1, 60))
    client = set_change(fake, PAYS)
    fake.received.clear()

    assert no_risky_change(client, SAID_YES._replace(text=closes)).answer == YES
    asked = [each.path for each in fake.received if "/issues" in each.path]
    assert len(asked) == len({*asked}) <= 2


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "message, why",
    [(None, "The record points to message"), ("msg_other", "another message than")],
)
def test_the_record_needs_the_message(
    fake: FakeGitHub, message: str | None, why: str
) -> None:
    """Whoever asks the gate has read the person's yes in chat."""
    assert why in held(fake, PAYS, pull=PULL._replace(message=message))


@pytest.mark.parametrize("name", LISTED)
def test_a_plan_that_changed_after_the_yes_waits(
    fake: FakeGitHub, app: Path, name: str
) -> None:
    """Whoever edits the list agrees to nothing."""
    path = planning(app) / name
    path.write_text(path.read_text() + "More.")
    publish(fake, app)

    assert f"{name} changed after the epic yes." in held(fake, PAYS)


def test_a_yes_that_did_not_cover_the_risks_is_not_enough(
    fake: FakeGitHub, app: Path
) -> None:
    """They have to have seen the risky changes."""
    approve(app, "epic", "EPIC.md")
    publish(fake, app)

    assert "didn't cover RISKS.md" in held(fake, PAYS)


@pytest.mark.usefixtures("app")
def test_a_listed_deletion_merges_before_launch(fake: FakeGitHub) -> None:
    """Until then the app holds made-up data only."""
    set_issue(fake, "<!-- goblin:E2.6 -->")

    assert no_risky_change(set_change(fake, DELETES), SAID_YES).answer == YES


@pytest.mark.parametrize("sign", ["LAUNCH.md", "launch", "leaks", "refactor"])
def test_a_listed_deletion_waits_once_people_use_the_app(
    fake: FakeGitHub, app: Path, sign: str
) -> None:
    """An app that somebody else began may have had people in it all along."""
    if sign == "LAUNCH.md":
        (planning(app) / sign).write_text("Live since Friday.")
    else:
        approve(app, sign, "EPIC.md")
    publish(fake, app)
    set_issue(fake, "<!-- goblin:E2.6 -->")

    assert "deleting data in app/old.py" in held(fake, DELETES)


@pytest.mark.usefixtures("app")
def test_a_change_that_github_hides_waits_whatever_was_agreed(
    fake: FakeGitHub,
) -> None:
    """Nobody can say yes to what can't be seen."""
    hidden = file("app/pay.py", "+charge(card)", additions=900)

    assert UNCLEAR in held(fake, hidden)


@pytest.mark.usefixtures("app")
def test_a_plan_that_cannot_be_read_is_no_yes(fake: FakeGitHub) -> None:
    """Only a file that isn't there may count as missing."""
    path = "/repos/o/r/contents/docs/goblin/LAUNCH.md"
    fake.on("GET", path, Reply(status=502, body={"message": "Bad Gateway"}))

    with pytest.raises(GitHubError):
        no_risky_change(set_change(fake, PAYS), SAID_YES)


@pytest.mark.usefixtures("app")
def test_the_message_reaches_the_rule(
    fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The script takes it, and only the fifth rule changes its answer."""
    client = set_change(fake, PAYS)
    assert decide(client, "o/r", 12, message=MESSAGE)["rules"][4]["answer"] == YES
    assert decide(client, "o/r", 12)["rules"][4]["answer"] == NO

    told = []

    def answer(*_: Any, message: str | None) -> dict[str, bool]:
        told.append(message)
        return {"safe": True}

    monkeypatch.setattr(merge_gate, "decide", answer)
    merge_gate.main(["o/r", "12", "--message", MESSAGE], api=fake.url)
    assert told == [MESSAGE]


def test_the_list_is_read_the_way_it_is_written() -> None:
    """What the person reads and what the gate reads can't drift apart."""
    risks = {"E2.1": KINDS, "E2.10": ("payments",)}

    assert [*read_list(plan(risks))] == [("E2.1", [*KINDS]), ("E2.10", ["payments"])]
    assert not [*read_list(plan({}))]


@pytest.mark.parametrize(
    "good, bad",
    [
        (" At worst: It breaks.", ""),
        (" Undo: Put it back.", ""),
        ("(payments)", "(payments, everything)"),
        ("(payments)", "()"),
        ("Issue E2.7", "Every issue"),
        ("- **Issue", "* **Issue"),
    ],
)
def test_a_list_in_another_form_covers_nothing(good: str, bad: str) -> None:
    """One odd line is enough, because the rest may be odd too."""
    page = plan({"E2.7": ("payments",)})
    assert good in page

    with pytest.raises(ApprovalError) as stopped:
        list(read_list(page.replace(good, bad)))

    assert str(stopped.value) == DAMAGED


def test_the_plan_and_the_gate_use_the_same_kinds() -> None:
    """A kind with two names would always wait. A hidden change always should."""
    assert {*KINDS} == {*WORDS, PACKAGES}
    assert UNCLEAR not in KINDS
    assert NOTHING in plan({})
