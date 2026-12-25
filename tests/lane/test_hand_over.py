"""The next thread starts from the note, without reading the last one."""

import json
from pathlib import Path
from typing import Any

import handoff
import pytest

from tests.lane.conftest import Ask
from tests.lane.fake_app import OWNER, FakeApp
from tests.safety.git_repo import STRIPE

NOTE = {
    "done": ["The booking form saves a visit (#2)."],
    "open": [],
    "tried": ["Sending mail from the page. The browser blocks it."],
    "next": "Build #5 with a failing test first.",
}


@pytest.fixture(name="note")
def make_note(tmp_path: Path) -> Path:
    """Draft a note."""
    path = tmp_path / "note.json"
    path.write_text(json.dumps(NOTE), encoding="utf-8")
    return path


def finish(filed: FakeApp, *issues: int) -> None:
    """Close these issues, the way a merge does."""
    for issue in issues:
        done = {"state": "closed", "state_reason": "completed"}
        filed.issues[issue - 1] |= done


def test_a_finished_epic_is_closed_with_a_note(
    filed: FakeApp, run: Ask, note: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The answer names the epic that the main chat starts next."""
    finish(filed, 2, 3)
    assert run("step", "--epic", 1)["step"] == "hand over"

    answer = run("hand-over", 1, "--note", note)

    assert filed.issues[0]["state"] == "closed"
    assert (answer["closed"], answer["next_epic"], answer["next_issue"]) == (True, 4, 5)
    assert handoff.main(["read", "--repo", "o/r"], api=filed.fake.url) == 0
    said = capsys.readouterr().out
    assert "the handoff note on #1 in o/r" in said
    assert "| Build #5 with a failing test first." in said
    assert '"Next" names #5. It\'s an open issue, so that fits.' in said


def test_an_epic_with_open_issues_isnt_closed(
    filed: FakeApp, run: Ask, note: Path
) -> None:
    """The refusal names them."""
    finish(filed, 2)

    said = run("hand-over", 1, "--note", note, code=4)

    assert "#3 in epic #1 isn't closed" in said
    assert not filed.fake.changes()


def test_stopping_halfway_leaves_the_epic_open(
    filed: FakeApp, run: Ask, note: Path
) -> None:
    """The next thread gets the same step from GitHub, and the note beside it."""
    before = run("step", "--epic", 1)

    answer = run("hand-over", 1, "--note", note, "--halfway")

    assert (answer["closed"], answer["next_epic"], answer["next_issue"]) == (
        False,
        1,
        2,
    )
    assert filed.issues[0]["state"] == "open"
    assert run("step", "--epic", 1) == before


def test_running_it_again_leaves_one_note(filed: FakeApp, run: Ask, note: Path) -> None:
    """A thread can stop right after the comment."""
    first = run("hand-over", 1, "--note", note, "--halfway")

    assert run("hand-over", 1, "--note", note, "--halfway") == first
    assert len(filed.said) == 1


def test_running_it_again_after_the_end_gives_the_same_answer(
    filed: FakeApp, run: Ask, note: Path
) -> None:
    """A thread can stop right after the epic closed. Another note comes too late."""
    finish(filed, 2, 3)
    first = run("hand-over", 1, "--note", note)

    assert run("hand-over", 1, "--note", note) == first
    assert len(filed.said) == 1

    note.write_text(json.dumps(NOTE | {"next": "Rest."}), encoding="utf-8")
    said = run("hand-over", 1, "--note", note, code=4)
    assert "#1 was handed over already" in said
    assert first["note"] in said


def test_an_epic_that_was_closed_by_hand_has_no_note(
    filed: FakeApp, run: Ask, note: Path
) -> None:
    """Nobody handed it over, so there's nothing to repeat."""
    finish(filed, 1, 2, 3)

    assert "isn't an open epic" in run("hand-over", 1, "--note", note, code=1)


@pytest.mark.parametrize(
    "change, words",
    [
        ({"next": f"Use {STRIPE}."}, "holds a Stripe key"),
        ({"open": "nothing"}, "as lists"),
        ({"approved": True}, "no more"),
    ],
)
def test_a_note_that_cant_be_kept_closes_nothing(
    filed: FakeApp, run: Ask, note: Path, change: dict[str, Any], words: str
) -> None:
    """It's as public as the repo, and it can't carry a yes."""
    finish(filed, 2, 3)
    note.write_text(json.dumps(NOTE | change), encoding="utf-8")

    said = run("hand-over", 1, "--note", note, code=4)

    assert (words in said, STRIPE in said) == (True, False)
    assert not filed.fake.changes()


def test_a_damaged_note_says_so(run: Ask, note: Path) -> None:
    """Python's own words wouldn't help."""
    note.write_text("{", encoding="utf-8")

    said = run("hand-over", 1, "--note", note, "--halfway", code=4)

    assert said == "The note isn't JSON.\n"


@pytest.mark.parametrize("number", [2, 6, 9])
def test_only_an_epic_is_handed_over(
    filed: FakeApp, run: Ask, note: Path, number: int
) -> None:
    """An issue isn't one, and neither is a stranger's list."""
    filed.add("- [ ] #2", author_association="NONE", user=OWNER)

    said = run("hand-over", number, "--note", note, code=1)

    assert f"#{number} isn't an open epic" in said


def test_the_last_epic_has_nothing_after_it(
    filed: FakeApp, run: Ask, note: Path
) -> None:
    """The person hears that everything they agreed to is built."""
    finish(filed, 1, 2, 3, 5)

    answer = run("hand-over", 4, "--note", note)

    assert (answer["next_epic"], answer["next_issue"]) == (None, None)
    assert answer["why"] == "No issue here is open."


def test_the_end_says_what_the_epic_used(filed: FakeApp, run: Ask, note: Path) -> None:
    """The person hears it with what comes next. Halfway there's nothing to sum up."""
    assert run("hand-over", 1, "--note", note, "--halfway")["used"] is None
    for issue in (2, 3):
        pull = filed.pull(issue)
        pull.pass_checks()
        pull.changes |= {"state": "closed", "merged_at": "2026-01-01T12:00:00Z"}
    finish(filed, 2, 3)

    used = run("hand-over", 1, "--note", note)["used"]

    assert used.startswith("Epic #1 took 2 issues and 12 hours, from its first")
    assert "Claude plan it used isn't known" in used


def test_an_epic_that_nobody_can_sum_up_still_ends(
    filed: FakeApp, run: Ask, note: Path
) -> None:
    """Its issues were closed by hand, so there's nothing to count."""
    finish(filed, 2, 3)

    answer = run("hand-over", 1, "--note", note)

    assert answer["closed"] is True
    assert answer["used"].startswith(
        "What the epic used couldn't be counted. No merged pull request closes"
    )
