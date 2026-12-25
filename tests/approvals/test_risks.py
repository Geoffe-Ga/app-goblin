"""The person sees each risky change before the yes, and nothing else is covered."""

from pathlib import Path

import pytest
from goblin.approvals.risks import KINDS, NOTHING, ListedRisk, agreed_kinds, read_risks
from goblin.gate.risk import PACKAGES, UNCLEAR, WORDS

from tests.approvals.apps import RISKS, approve, planning, refused, run

BOOKINGS = ListedRisk("E2.6", frozenset({"deleting data"}))
DEPOSIT = ListedRisk("#40", frozenset({"payments", "secrets"}))


def test_every_change_on_the_list_is_read() -> None:
    """The words around the list are for the person."""
    assert read_risks(RISKS.encode()) == [BOOKINGS, DEPOSIT]


def test_an_epic_without_risks_says_so() -> None:
    """An empty list could also be a forgotten one."""
    assert not read_risks(f"# Risky changes\r\n\r\n{NOTHING}\r\n".encode())


@pytest.mark.parametrize(
    "good, bad",
    [
        (" At worst: a visit is lost.", ""),
        (" Undo: they can't be recovered after 30 days.", ""),
        ("Undo: they can't be recovered after 30 days.", "Undo: "),
        ("Deletes old bookings. ", ""),
        ("Issue E2.6 (deleting data)", "Issue E2.6"),
        ("- **Issue E2.6", "* **Issue E2.6"),
        ("- **Issue E2.6", "  1. **Issue E2.6"),
        ("(deleting data)", "(tidying up)"),
        ("(payments, secrets)", "(payments, everything)"),
    ],
)
def test_a_line_that_leaves_something_out_cannot_be_shown(
    app: Path, capsys: pytest.CaptureFixture[str], good: str, bad: str
) -> None:
    """What changes, the worst case and the way back are all there, or nothing is."""
    assert good in RISKS
    (planning(app) / "RISKS.md").write_text(RISKS.replace(good, bad))

    assert run(app, "ask", "epic") == 1

    assert "RISKS.md " in refused(capsys)
    assert not (planning(app) / "state.json").exists()


def test_a_list_with_nothing_on_it_cannot_be_shown(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reason shows how to write a line."""
    (planning(app) / "RISKS.md").write_text("# Risky changes\n")

    assert run(app, "ask", "epic") == 1
    assert "Undo: they can't be recovered after 30 days." in refused(capsys)


def test_the_epics_yes_always_covers_the_list(app: Path) -> None:
    """A change added to the list later asks again."""
    approve(app, "epic")
    risks = planning(app) / "RISKS.md"
    risks.write_text(risks.read_text() + RISKS.splitlines()[-1] + "\n")

    assert run(app, "check", "epic", "--message", "msg_01AbCdEf") == 1


def test_the_yes_covers_the_issue_and_not_the_kind() -> None:
    """A deposit in issue 40 says nothing about a price change in issue 41."""
    risks = [BOOKINGS, DEPOSIT]

    assert agreed_kinds(risks, {"#40"}, False) == {"payments", "secrets"}
    assert not agreed_kinds(risks, {"#41"}, False)
    assert agreed_kinds(risks, {"#6", "E2.6"}, False) == {"deleting data"}


def test_deleting_real_peoples_data_waits_each_time() -> None:
    """Being on the list isn't enough once real people use the app."""
    risks = [BOOKINGS, DEPOSIT]

    assert agreed_kinds(risks, {"E2.6", "#40"}, True) == {"payments", "secrets"}


def test_the_list_and_the_gate_use_the_same_kinds() -> None:
    """A kind with two names would always wait. A hidden change always should."""
    assert {*KINDS} == {*WORDS, PACKAGES}
    assert UNCLEAR not in KINDS
