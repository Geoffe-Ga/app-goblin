"""A changed test of what a rescued app does today waits for the person."""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from goblin.gate.parts import NO, YES
from goblin.gate.risk import leaves_the_gate_alone
from goblin.rescue.refactor.kept import SCRIPT, VISITS
from goblin.rescue.repair import replay

from tests.gate.pull import PATH, PULL, set_pull
from tests.gate.test_check_settings import set_file
from tests.github.fake import FakeGitHub, set_pages

MEMBER = {"who": "a member", "request": "GET /me", "gets": {"status": 200}}
STRANGER = {"who": "a stranger", "request": "GET /me", "gets": {"status": 401}}
RECORD: dict[str, Any] = {
    "start": {"run": ["npm", "start"], "settings": {}},
    "accounts": {"a member": {"email": "sam@example.com"}},
    "everyone": [],
    "visits": [MEMBER, STRANGER],
}
NEW = {"who": "a stranger", "request": "GET /admin", "gets": {"status": 404}}


def after(change: Callable[[dict[str, Any]], object]) -> str:
    """Return the record with one change in it."""
    held = copy.deepcopy(RECORD)
    change(held)
    return json.dumps(held)


@pytest.mark.parametrize(
    "text",
    [
        json.dumps(RECORD, indent=4),
        after(lambda held: held["visits"].append(NEW)),
        after(lambda held: held["visits"].insert(0, NEW)),
        after(lambda held: held["accounts"].update({"an admin": {}})),
    ],
)
def test_an_added_visit_passes(fake: FakeGitHub, text: str) -> None:
    """Closing a leak adds the lock to the visits, and that's no question."""
    client = set_file(fake, VISITS, json.dumps(RECORD), text)

    assert leaves_the_gate_alone(client, PULL).answer == YES


@pytest.mark.parametrize(
    "text",
    [
        after(lambda held: held["visits"].pop()),
        after(lambda held: held["visits"].reverse()),
        after(lambda held: held["visits"][1]["gets"].update(status=200)),
        after(lambda held: held["start"].update(run=["true"])),
        after(lambda held: held["accounts"].clear()),
        after(lambda held: held.pop("visits")),
        "[]",
        "{",
    ],
)
def test_a_changed_or_missing_visit_waits(fake: FakeGitHub, text: str) -> None:
    """The app may do something else now, and only the person knows if it should."""
    client = set_file(fake, VISITS, json.dumps(RECORD), text)

    found = leaves_the_gate_alone(client, PULL)

    assert found.answer == NO
    assert found.reason == f"This waits for the person. It touches {VISITS}."


def test_only_app_goblins_own_script_may_replace_the_script(fake: FakeGitHub) -> None:
    """One that always says yes would leave every visit where it is."""
    ours = Path(replay.__file__).read_text(encoding="utf-8")
    client = set_file(fake, SCRIPT, "an older one", ours)
    assert leaves_the_gate_alone(client, PULL).answer == YES

    client = set_file(fake, SCRIPT, ours, "raise SystemExit(0)")
    assert leaves_the_gate_alone(client, PULL).answer == NO


@pytest.mark.parametrize(
    ("changed", "answer"),
    [
        ({"filename": VISITS, "status": "added"}, YES),
        ({"filename": VISITS, "status": "removed"}, NO),
        (
            {
                "filename": "old.json",
                "previous_filename": VISITS,
                "status": "renamed",
            },
            NO,
        ),
        ({"filename": "tests/behavior/test_shop.py", "status": "removed"}, YES),
    ],
)
def test_the_first_record_passes_and_a_lost_one_waits(
    fake: FakeGitHub, changed: dict[str, str], answer: str
) -> None:
    """There's nothing to compare in these. Another app may use the same folder."""
    counts = {"sha": "12" * 20, "additions": 0, "deletions": 0, "patch": ""}
    set_pages(fake, f"{PATH}/files", [changed | counts])

    assert leaves_the_gate_alone(set_pull(fake), PULL).answer == answer
