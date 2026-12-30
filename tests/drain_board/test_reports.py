"""What a report may hold, and how it changes the board."""

from typing import Any

import pytest

from drain_board.counts import VERSION

from .conftest import HOUR, QUESTION, Call, entry


@pytest.fixture(autouse=True)
def one_repo(tool: Call) -> None:
    """Put one repo on the list."""
    tool("drain_add_repo", "page", repo="you/tea-timer")


def held(tool: Call) -> dict[str, Any]:
    """Read the one repo back."""
    repo: dict[str, Any] = tool("drain_show_history")["structuredContent"]["repos"][0]
    return repo


def test_a_report_shows_on_the_board(tool: Call) -> None:
    tool("drain_report", repos=[entry(questions=[QUESTION])])
    assert held(tool) == {
        "repo": "you/tea-timer",
        "name": "tea-timer",
        "open": 5,
        "checked": "2026-01-15T20:07:00Z",
        "hours": [[HOUR - 10, 2, 0], [HOUR - 1, 0, 3]],
        "questions": [QUESTION],
    }


def test_the_next_check_starts_a_little_earlier(tool: Call) -> None:
    tool("drain_report", repos=[entry()])
    due = tool("drain_list_repos")["structuredContent"]["repos"]
    assert due == [{"repo": "you/tea-timer", "from": "2026-01-15T17:00:00Z"}]


def test_hours_sent_again_replace_the_old_ones_and_no_others(tool: Call) -> None:
    tool("drain_report", repos=[entry()])
    later = entry(open=4, hours=[[0, 0, 4]], **{"from": "2026-01-15T19:00:00Z"})
    for _ in range(2):
        tool("drain_report", repos=[later])
    assert held(tool)["hours"] == [[HOUR - 10, 2, 0], [HOUR - 1, 0, 4]]
    assert held(tool)["open"] == 4


def test_questions_stay_until_a_new_list_comes(tool: Call) -> None:
    tool("drain_report", repos=[entry(questions=[QUESTION])])
    tool("drain_report", repos=[entry()])
    assert held(tool)["questions"] == [QUESTION]
    tool("drain_report", repos=[entry(questions=[])])
    assert held(tool)["questions"] == []


BAD = {
    "no repos": [],
    "not a list": "you/tea-timer",
    "not an object": ["you/tea-timer"],
    "the same repo twice": [entry(), entry("You/tea-timer")],
    "a field nobody knows": [entry(title="Fix the lid")],
    "a missing field": [{"repo": "you/tea-timer"}],
    "a negative count": [entry(open=-1)],
    "true as a count": [entry(open=True)],
    "an hour that never was": [entry(**{"from": "2026-13-01T00:00:00Z"})],
    "an hour as a number": [entry() | {"from": 7}],
    "too long ago": [entry(**{"from": "2025-01-01T00:00:00Z"})],
    "an hour still to come": [entry(hours=[[11, 1, 0]])],
    "hours out of order": [entry(hours=[[2, 1, 0], [1, 1, 0]])],
    "half an hour's row": [entry(hours=[[2, 1]])],
    "a link that leaves Duet": [
        entry(questions=[QUESTION | {"web": "https://example.com/"}])
    ],
    "a link that runs something": [
        entry(questions=[QUESTION | {"app": "javascript:alert(1)"}])
    ],
    "a look-alike address": [
        entry(
            questions=[
                QUESTION | {"web": "https://claude.ai.example.com/messages/chan_a"}
            ]
        )
    ],
    "a question with no words": [entry(questions=[QUESTION | {"text": "  "}])],
    "a question that's a number": [entry(questions=[QUESTION | {"text": 7}])],
    "an essay": [entry(questions=[QUESTION | {"text": "x" * 201}])],
}


@pytest.mark.parametrize("repos", BAD.values(), ids=BAD.keys())
def test_anything_else_is_refused_and_changes_nothing(tool: Call, repos: Any) -> None:
    assert tool("drain_report", repos=repos)["isError"]
    assert held(tool)["open"] is None


@pytest.mark.parametrize(
    ("sent", "is_old"),
    [
        ({}, True),
        ({"script": VERSION - 1}, True),
        ({"script": VERSION}, False),
        ({"script": VERSION + 1}, False),
    ],
)
def test_an_old_copy_of_the_script_is_named_and_its_counts_still_go_in(
    tool: Call, sent: dict[str, int], is_old: bool
) -> None:
    answer = tool("drain_report", repos=[entry()], **sent)
    assert answer["structuredContent"] == {"saved": 1, "script_is_old": is_old}
    assert ("newer copy" in answer["content"][0]["text"]) == is_old
    assert held(tool)["open"] == 5


@pytest.mark.parametrize("script", ["2", True, None, -1])
def test_a_version_that_is_no_number_is_refused(tool: Call, script: Any) -> None:
    assert tool("drain_report", repos=[entry()], script=script)["isError"]
    assert held(tool)["open"] is None
