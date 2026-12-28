"""The merge gate takes "Build it now" as the yes to the risks that a report names."""

import json
from pathlib import Path
from typing import Any

import flare
import pytest
from goblin.gate.parts import NO, PullRequest
from goblin.gate.risk import no_risky_change
from goblin.github.client import Client

from tests.epic.conftest import planning
from tests.flare.conftest import DRAFT
from tests.flare.test_answer import PAY
from tests.lane.conftest import Ask, make_filed, make_run
from tests.lane.fake_app import FakeApp

__all__ = ["make_filed", "make_run"]

ANSWER = "msg_02GhIjKl"
PAYS = "+chargeCard(total)"


@pytest.fixture(name="flares")
def make_flares(filed: FakeApp, capsys: pytest.CaptureFixture[str]) -> Ask:
    """Return a way to run the script behind the flare skill."""

    def flares(command: str, *options: object) -> Any:
        """Return its answer."""
        given = [command, "o/r", *map(str, options)]
        assert flare.main(given, api=filed.fake.url) == 0, capsys.readouterr()
        return json.loads(capsys.readouterr().out)

    return flares


@pytest.fixture(name="agree")
def make_agree(flares: Ask, app: Path, tmp_path: Path) -> Ask:
    """Return a way to report something risky and answer the question."""

    def agree(choice: str, *kinds: str, parts: int = 0) -> list[int]:
        """Return the numbers of its issues."""
        risks = [PAY | {"kinds": [kind]} for kind in kinds]
        feature = {"said": "Let me pay", "kind": "feature", "title": "feat: pay"}
        kept = {name: DRAFT[name] for name in ("priority", "hole", "goal", "done")}
        piece: dict[str, Any] = {
            "title": "t",
            "goal": "g",
            "done": ["d"],
            "lines": 9,
            "risks": risks,
        }
        split = [piece | {"title": str(number)} for number in range(parts)]
        more: dict[str, Any] = (
            {"parts": split} if parts else {"lines": 9, "risks": risks}
        )
        draft = tmp_path / "draft.json"
        draft.write_text(json.dumps(feature | kept | more), encoding="utf-8")
        asked = flares("file", "--folder", app, "--draft", draft)["ask"]
        said = ("--version", asked["version"], "--message", ANSWER, "--from", "chat")
        numbers: list[int] = asked["issues"]
        flares("answer", numbers[0], choice, *said)
        return numbers

    return agree


def judge(filed: FakeApp, run: Ask, issue: int, patch: str, held: str = ANSWER) -> Any:
    """Return the lane's step for a finished change that builds this issue."""
    filed.issues[issue - 1]["user"] = filed.issues[0]["user"]
    filed.pull(issue).patch = patch
    filed.pulls[-1].pass_checks()
    return run("step", "--message", held)


def test_now_covers_the_risk_they_read_about(
    filed: FakeApp, run: Ask, agree: Ask
) -> None:
    """They were asked once, so the merge asks nothing."""
    (issue,) = agree("now", "payments")
    # Saving it on GitHub's website ends each line in another way.
    held = filed.issues[issue - 1]
    held["body"] = held["body"].replace("\n", "\r\n")

    assert judge(filed, run, issue, PAYS)["step"] == "merge"


def test_each_part_of_a_split_report_is_covered(
    filed: FakeApp, run: Ask, agree: Ask
) -> None:
    """The second one gets merged when the first is closed already."""
    first, second = agree("now", "payments", "secrets", parts=2)
    filed.issues[first - 1] |= {"state": "closed", "state_reason": "completed"}

    assert judge(filed, run, second, PAYS)["step"] == "merge"


@pytest.mark.parametrize(
    "case, reason",
    [
        (("backlog", PAYS, ANSWER), 'haven\'t said "Build it now" about #{issue}'),
        (("now", PAYS, "msg_9"), "points to another message than yours"),
        (("now", "+readToken()", ANSWER), 'Their "Build it now" doesn\'t cover that.'),
    ],
)
def test_nothing_else_is_covered(
    filed: FakeApp, run: Ask, agree: Ask, case: tuple[str, str, str], reason: str
) -> None:
    """Later isn't now, and a yes to a payment isn't one to a secret."""
    choice, patch, held = case
    (issue,) = agree(choice, "payments")

    answer = judge(filed, run, issue, patch, held)

    assert answer["step"] == "ask"
    assert reason.format(issue=issue) in answer["why"]


def test_closing_a_planned_issue_too_says_how_to_go_on(
    filed: FakeApp, run: Ask, agree: Ask
) -> None:
    """They agreed to both, in two messages, and the gate gets only one."""
    (issue,) = agree("now", "payments")
    alone = judge(filed, run, issue, "+readToken()")["why"]
    assert "from the plan" not in alone
    planned = next(
        each["number"]
        for each in filed.issues
        if "<!-- goblin:E1.1 -->" in (each["body"] or "")
    )
    pull = filed.pulls[-1]
    pull.body = f"Closes #{issue}\nCloses #{planned}"

    both = no_risky_change(
        Client("key", filed.fake.url),
        PullRequest("o/r", pull.number, pull.commit, pull.body, message=ANSWER),
    )

    assert both.answer == NO
    assert "It also closes an issue from the plan" in both.reason


def test_words_that_changed_after_the_yes_dont_count(
    filed: FakeApp, run: Ask, agree: Ask
) -> None:
    """Somebody could add a kind of risk to the list."""
    (issue,) = agree("now", "payments")
    held = filed.issues[issue - 1]
    held["body"] = held["body"].replace("Risk (payments)", "Risk (payments, secrets)")

    answer = judge(filed, run, issue, PAYS)

    assert answer["step"] == "ask"
    assert f"#{issue} changed after they said yes to it" in answer["why"]


def test_a_copy_of_a_report_lends_no_yes(filed: FakeApp, run: Ask, agree: Ask) -> None:
    """Whoever copies the text, answer included, would get another change through."""
    (issue,) = agree("now", "payments")
    held = filed.issues[issue - 1]
    copied = filed.add(held["body"], title=held["title"], user=held["user"])

    assert judge(filed, run, copied["number"], PAYS)["step"] == "ask"


def test_an_answer_that_isnt_theirs_is_no_answer(
    filed: FakeApp, run: Ask, agree: Ask
) -> None:
    """A line from an issue that nobody filed with flare proves nothing."""
    (issue,) = agree("now", "payments")
    held = filed.issues[issue - 1]
    held["body"] = held["body"].partition("\n")[2]

    assert judge(filed, run, issue, PAYS)["step"] == "ask"


def test_deleting_data_is_asked_about_again_once_people_use_the_app(
    filed: FakeApp, run: Ask, agree: Ask, app: Path
) -> None:
    """Before the launch there's only made-up data to lose."""
    (issue,) = agree("now", "deleting data", "payments")
    assert judge(filed, run, issue, "+delete(bookings)")["step"] == "merge"

    planning(app, "LAUNCH.md").write_text("# Launched\n", encoding="utf-8")
    assert run("step", "--message", ANSWER)["step"] == "ask"
    filed.pulls[0].patch = PAYS
    assert run("step", "--message", ANSWER)["step"] == "merge"
