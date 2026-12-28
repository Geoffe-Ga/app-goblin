"""The owner's rule: the board only ever holds repos that the person added."""

import json
import sqlite3
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from drain_board.app import PATH, make_app
from drain_board.reports import MAX_REPOS, RepoReport
from drain_board.store import Store

from .conftest import NOW, QUESTION, Call, authorize, entry


def test_a_new_board_knows_no_repos(tool: Call) -> None:
    assert tool("drain_list_repos")["structuredContent"] == {"repos": []}
    assert tool("drain_show_history")["structuredContent"]["repos"] == []


def test_an_assistant_cannot_add_or_remove_a_repo(rpc: Call) -> None:
    for name in ("drain_add_repo", "drain_remove_repo"):
        sent = {"name": name, "arguments": {"repo": "you/tea-timer"}}
        assert rpc("tools/call", sent, "duet").status_code == 403
        listed = rpc("tools/list", who="duet").json()["result"]["tools"]
        assert name not in [t["name"] for t in listed]


def test_the_page_cannot_send_counts(rpc: Call) -> None:
    sent = {"name": "drain_report", "arguments": {"repos": [entry()]}}
    assert rpc("tools/call", sent, "page").status_code == 403


def test_a_report_with_one_unlisted_repo_is_refused_whole(
    tool: Call, file: Path
) -> None:
    tool("drain_add_repo", "page", repo="you/tea-timer")
    told = tool("drain_report", repos=[entry(), entry("acme/secret-plan")])
    assert told["isError"]
    # Neither the answer nor the file holds the name.
    assert "secret-plan" not in json.dumps(told)
    assert b"secret-plan" not in file.read_bytes()
    # The listed repo's part wasn't kept either.
    board = tool("drain_show_history")["structuredContent"]
    assert board["repos"][0]["open"] is None


def test_removing_a_repo_deletes_what_was_held(tool: Call, file: Path) -> None:
    tool("drain_add_repo", "page", repo="you/tea-timer")
    tool("drain_add_repo", "page", repo="you/moss-garden")
    both = [entry(questions=[QUESTION]), entry("you/moss-garden")]
    tool("drain_report", repos=both)
    assert b"kettle" in file.read_bytes()

    gone = tool("drain_remove_repo", "page", repo="you/tea-timer")
    assert gone["structuredContent"] == {"removed": True}
    # Overwritten, and not only out of sight.
    assert b"kettle" not in file.read_bytes()
    assert b"tea-timer" not in file.read_bytes()
    with sqlite3.connect(file) as db:
        assert db.execute("SELECT count(*) FROM hours").fetchone() == (2,)
        assert db.execute("SELECT count(*) FROM questions").fetchone() == (0,)
    # A check that was already under way can't bring it back.
    assert tool("drain_report", repos=[entry()])["isError"]
    assert "tea-timer" not in json.dumps(tool("drain_show_dashboard"))


def test_adding_it_again_starts_from_an_empty_past(tool: Call) -> None:
    tool("drain_add_repo", "page", repo="you/tea-timer")
    tool("drain_report", repos=[entry()])
    tool("drain_remove_repo", "page", repo="you/tea-timer")
    tool("drain_add_repo", "page", repo="you/tea-timer")
    listed = tool("drain_list_repos")["structuredContent"]["repos"]
    assert listed == [{"repo": "you/tea-timer", "from": "2025-12-31T20:00:00Z"}]


def test_two_people_never_see_each_other(tool: Call) -> None:
    tool("drain_add_repo", "page", repo="you/tea-timer")
    tool("drain_report", repos=[entry()])
    assert tool("drain_show_history", "other")["structuredContent"]["repos"] == []
    assert tool("drain_report", "other", repos=[entry()])["isError"]
    gone = tool("drain_remove_repo", "other", repo="you/tea-timer")
    assert gone["structuredContent"] == {"removed": False}
    assert tool("drain_show_history")["structuredContent"]["repos"][0]["open"] == 5


def test_the_same_repo_counts_once_whatever_its_capitals(tool: Call) -> None:
    tool("drain_add_repo", "page", repo="you/Tea-Timer")
    again = tool("drain_add_repo", "page", repo=" YOU/tea-timer ")
    assert again["structuredContent"] == {"added": False}
    assert tool("drain_report", repos=[entry()])["structuredContent"] == {"saved": 1}


@pytest.mark.parametrize("name", ["tea-timer", "a/b/c", "you/..", "you/tea timer", ""])
def test_a_repo_needs_an_owner_and_a_name(tool: Call, name: str) -> None:
    assert tool("drain_add_repo", "page", repo=name)["isError"]


def test_the_list_has_an_end(tool: Call) -> None:
    for number in range(MAX_REPOS):
        tool("drain_add_repo", "page", repo=f"you/repo-{number}")
    assert tool("drain_add_repo", "page", repo="you/one-more")["isError"]


def test_the_owners_first_repos_are_added_once_and_for_one_person(file: Path) -> None:
    def listed(
        first: str, who: str, name: str = "drain_list_repos", **sent: str
    ) -> str:
        # A new app each time, as after a restart.
        app = make_app(Store(file), authorize, lambda: NOW, tuple(first.split()))
        ask = {"name": name, "arguments": sent}
        answer = TestClient(app).post(
            PATH,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": ask},
            headers={"Authorization": f"Bearer oat_{who}"},
        )
        return json.dumps(answer.json()["result"]["structuredContent"])

    first = "you/tea-timer you/moss-garden"
    assert "tea-timer" in listed(first, "page")
    assert "moss-garden" in listed(first, "duet")
    assert listed(first, "other") == '{"repos": []}'
    listed(first, "page", "drain_remove_repo", repo="you/tea-timer")
    assert "tea-timer" not in listed(first, "page")
    assert "kite-club" not in listed("you/kite-club", "page")


def test_the_first_check_of_a_day_counts_two_weeks_again(store: Store) -> None:
    store.add("one", "you/tea-timer")
    midnight = 20468 * 24
    report = RepoReport("you/tea-timer", 1, midnight - 5, (), None)
    store.save("one", (report,), (midnight - 1) * 3600)
    assert store.due("one", midnight) == [("you/tea-timer", midnight - 15 * 24)]
    store.save("one", (report,), midnight * 3600)
    assert store.due("one", midnight + 1) == [("you/tea-timer", midnight - 3)]
