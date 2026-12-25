"""One yes covers the whole list, and only as it was shown."""

import re
from pathlib import Path
from typing import Any

import approvals
import file_epic
import pytest

from tests.epic.conftest import change, issue, planning, write

COVERED = ("--file", "EPIC.md", "--file", "RISKS.md", "--file", "epic.json")
HELD = ("--message", "msg_01AbCdEf")
# How the merge gate reads a line of RISKS.md.
GATE = re.compile(
    r"- \*\*Issue (?P<issue>#[1-9][0-9]*|[A-Za-z0-9.-]+) \((?P<kinds>[^)]+)\):\*\* "
    r"(?P<change>\S.*?) At worst: (?P<worst>\S.*?) Undo: (?P<undo>\S.*)"
)


def show(app: Path) -> int:
    """Run the script just before the list is shown."""
    return file_epic.main(["show", "--folder", str(app)])


def approve(app: Path, command: str, *options: str) -> int:
    """Record or check the yes to the epic."""
    return approvals.main([command, "epic", "--folder", str(app), *HELD, *options])


def read(app: Path, name: str) -> str:
    """Return one of the app's planning files."""
    return planning(app, name).read_text(encoding="utf-8")


def test_the_list_opens_on_the_risky_changes_and_names_every_issue(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """All of it is in plain words, in the order it gets built."""
    write(app)
    capsys.readouterr()

    assert show(app) == 0
    shown = capsys.readouterr().out
    assert read(app, "EPIC.md").startswith(shown.rstrip("\n"))
    assert shown.startswith(
        "# Salon Calls: the epic\n\n"
        "**This is everything that gets built,** 3 issues in the order they come. "
    )
    assert shown.partition("## Risky changes, so read these first\n\n")[2] == (
        "Each of these could hurt the app or the people in it if it went wrong. The "
        "words in brackets say what kind of risk it is.\n\n"
        "**Your yes covers every change of that kind in that issue,** and not only the "
        "one described. After a yes to a deposit, a second payment in the same issue "
        "wouldn't be asked about again. A kind that isn't listed for an issue still "
        "stops and asks you.\n\n"
        "- **Issue E1.2 (personal data, database changes):** Starts to keep the name "
        "and phone number of everyone who books. At worst: a stranger reads who visits "
        "the salon and when. Undo: the list can be emptied, but what was read stays "
        "read.\n"
        "- **Issue E2.1 (sign-in):** Decides who gets to see the visits. At worst: a "
        "mistake lets anyone in. Undo: yes, by going back to the version before it."
        "\n\n"
        "## E1. Book a visit\n\n"
        "A customer books a free time from a phone, and the salon sees it.\n\n"
        "- **E1.1:** A button on the page saves one made-up visit, and shows it.\n"
        "- **E1.2:** A customer sees the free times of a day and takes one. **Risky, "
        "see above.**\n\n"
        "## E2. Sign in as staff\n\n"
        "Only the salon's own people see who booked.\n\n"
        "- **E2.1:** Only someone who signed in as staff sees who booked. **Risky, see "
        "above.**\n"
    )


def test_the_gate_can_read_every_risky_change(app: Path) -> None:
    """It holds one that isn't there, so a line it can't read would stop the build."""
    write(app)

    lines = [
        line for line in read(app, "RISKS.md").splitlines() if line.startswith("- ")
    ]
    found = [GATE.fullmatch(line) for line in lines]
    assert [each and (each["issue"], each["kinds"]) for each in found] == [
        ("E1.2", "personal data, database changes"),
        ("E2.1", "sign-in"),
    ]
    assert all(line in read(app, "EPIC.md") for line in lines)
    assert "a kind that isn't listed for the issue it closes" in read(app, "RISKS.md")


def test_an_epic_with_nothing_risky_says_so(app: Path) -> None:
    """An empty part could also mean that nobody looked."""
    change(app, lambda held: issue(held, "E1.2").update(risks=[]))
    change(app, lambda held: issue(held, "E2.1").update(risks=[]))
    write(app)

    said = "Nothing in this epic is risky."
    assert said in read(app, "RISKS.md").splitlines()
    assert f"read these first\n\n{said}\n\n## E1. " in read(app, "EPIC.md")


def test_one_yes_covers_the_list_as_it_was_shown(app: Path) -> None:
    """Making the same pages again doesn't take the yes away."""
    write(app)
    show(app)
    assert approve(app, "record", "--from", "chat") == 0
    assert approve(app, "check", *COVERED) == 0

    write(app)
    assert approve(app, "check", *COVERED) == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"plain": "Anyone can take a time that's gone."},
        {"goal": "Skip the check for free times."},
        {"risks": []},
    ],
)
def test_changing_the_list_after_the_yes_asks_again(
    app: Path, capsys: pytest.CaptureFixture[str], changes: dict[str, Any]
) -> None:
    """Also when only the words inside an issue change, which the list doesn't show."""
    write(app)
    show(app)
    approve(app, "record", "--from", "chat")
    change(app, lambda held: issue(held, "E1.2").update(changes))
    assert approve(app, "check", *COVERED) == 1
    assert "changed after the epic yes" in capsys.readouterr().err

    write(app)
    assert approve(app, "check", *COVERED) == 1
    show(app)
    approve(app, "record", "--from", "chat")
    assert approve(app, "check", *COVERED) == 0


def test_an_old_page_is_never_shown(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They'd say yes to one list, and another would get filed."""
    assert show(app) == 1
    assert 'Run "write" first' in capsys.readouterr().err

    write(app)
    change(app, lambda held: issue(held, "E1.2").update(goal="Something else."))
    capsys.readouterr()
    assert show(app) == 1
    captured = capsys.readouterr()
    assert (captured.out, "E1.2.md isn't made from epic.json" in captured.err) == (
        "",
        True,
    )
    assert not planning(app, "state.json").exists()


def test_a_damaged_state_file_stops_it(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No yes could be recorded after this one."""
    write(app)
    planning(app, "state.json").write_text("[", encoding="utf-8")

    assert show(app) == 1
    assert "state.json is damaged" in capsys.readouterr().err


def test_a_list_changed_by_hand_is_kept(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person may have written on it."""
    write(app)
    planning(app, "EPIC.md").write_text("Not on Mondays!", encoding="utf-8")

    assert write(app) == 1
    assert "EPIC.md was written or changed by hand" in capsys.readouterr().err
    assert read(app, "EPIC.md") == "Not on Mondays!"


RISK = {"kinds": ["payments"], "change": "A.", "worst": "B.", "undo": "C."}


@pytest.mark.parametrize(
    "changes, problem",
    [
        ({"plain": ""}, 'E1.2 needs words in "plain".'),
        ({"plain": "Calls `book()`."}, 'E1.2 has code in "plain".'),
        ({"risks": None}, 'E1.2 needs "risks", a list.'),
        ({"risks": [RISK | {"worst": " "}]}, 'E1.2, risk 1 needs words in "worst".'),
        ({"risks": [RISK, RISK | {"undo": "<!--"}]}, "E1.2, risk 2 has a hidden"),
        ({"risks": [RISK | {"kinds": []}]}, 'E1.2, risk 1 needs "kinds", one or more'),
        ({"risks": [RISK | {"kinds": ["money"]}]}, 'E1.2, risk 1 needs "kinds"'),
        ({"risks": [RISK | {"kinds": "payments"}]}, 'E1.2, risk 1 needs "kinds"'),
        ({"risks": ["payments"]}, "E1.2, risk 1 has to be an object"),
    ],
)
def test_what_the_person_reads_has_to_be_whole(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, Any],
    problem: str,
) -> None:
    """A change they can't judge isn't one they can say yes to."""
    change(app, lambda held: issue(held, "E1.2").update(changes))

    assert write(app) == 1
    assert problem in capsys.readouterr().err
