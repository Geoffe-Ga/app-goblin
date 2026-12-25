"""The issue, the checks and the conflicts each get a yes only when it's true."""

import base64
from inspect import unwrap
from typing import Any

import pytest
from goblin.gate.decide import RULES, find_pull
from goblin.gate.parts import NO, NOT_CHECKED, YES, Answer, MovedOnError
from goblin.gate.rules import (
    CLEAN,
    NO_ISSUE,
    NO_WORKFLOW,
    NOTHING_RAN,
    STILL_COUNTING,
    closes_an_approved_issue,
    every_check_passed,
    nothing_is_in_the_way,
)
from goblin.github.client import Client, GitHubError

from tests.gate.pull import COMMIT, PATH, PULL, set_pull
from tests.github.fake import Answer as Reply
from tests.github.fake import FakeGitHub, set_pages

CONTENTS = "/repos/o/r/contents/.github/workflows"
ON_PULLS = '"on":\n  pull_request:\n    branches: [main]\n'


def set_issue(
    fake: FakeGitHub, number: int, rights: str = "admin", **changes: Any
) -> None:
    """Answer with an open issue by a person who has these rights."""
    writer = {"login": f"writer{number}", "type": "User"}
    issue = {"state": "open", "user": writer, "body": "Approved by the owner."}
    fake.on("GET", f"/repos/o/r/issues/{number}", Reply(body=issue | changes))
    path = f"/repos/o/r/collaborators/writer{number}/permission"
    fake.on("GET", path, Reply(body={"permission": rights}))


def judge_issue(fake: FakeGitHub, **changes: Any) -> Answer:
    """Ask the first rule about a pull request, the way the gate finds it."""
    client = set_pull(fake, **changes)
    return closes_an_approved_issue(client, find_pull(client, "o/r", 12))


def check_run(name: str, conclusion: str | None = "success") -> dict[str, Any]:
    """Make up a check. One without a conclusion hasn't finished."""
    return {
        "id": name,
        "name": name,
        "status": "completed" if conclusion else "in_progress",
        "conclusion": conclusion,
        "html_url": "https://github.com/o/r/runs/1",
        "app": {"slug": "github-actions"},
    }


def workflow_run(number: int, conclusion: str | None, **changes: Any) -> dict[str, Any]:
    """Make up a run of the CI workflow for the judged commit."""
    return {
        "id": number,
        "path": ".github/workflows/ci.yml",
        "status": "completed" if conclusion else "in_progress",
        "conclusion": conclusion,
        "head_sha": COMMIT,
    } | changes


def set_checks(
    fake: FakeGitHub,
    checks: list[dict[str, Any]],
    runs: list[dict[str, Any]],
    workflows: dict[str, str] | None = None,
) -> Client:
    """Answer with these checks, runs and workflows on the main branch."""
    commit = f"/repos/o/r/commits/{COMMIT}"
    set_pages(fake, f"{commit}/check-runs", checks, inside="check_runs")
    set_pages(fake, f"{commit}/statuses", [])
    asked = f"head_sha={COMMIT}&event=pull_request&"
    path = "/repos/o/r/actions/runs"
    set_pages(fake, path, runs, query=asked, inside="workflow_runs")
    files = {"ci.yml": ON_PULLS} if workflows is None else workflows
    listed = [{"path": f".github/workflows/{name}"} for name in files]
    fake.on("GET", CONTENTS, Reply(body=listed))
    for name, text in files.items():
        content = {"content": base64.b64encode(text.encode()).decode()}
        fake.on("GET", f"{CONTENTS}/{name}", Reply(body=content))
    return set_pull(fake)


def set_state(
    fake: FakeGitHub, comments: list[dict[str, Any]] | None = None, **changes: Any
) -> Client:
    """Answer with a pull request in this state, and these comments on its code."""
    fake.on("GET", "/repos/o/r", Reply(body={"default_branch": "main"}))
    set_pages(fake, f"{PATH}/comments", comments or [])
    return set_pull(fake, **changes)


def line_comment(number: int, login: str, answers: int | None = None) -> dict[str, Any]:
    """Make up a comment on a line of code by somebody who works on the repo."""
    return {
        "id": number,
        "in_reply_to_id": answers,
        "user": {"login": login, "type": "User"},
        "author_association": "COLLABORATOR",
        "path": "app/a.py",
        "line": 3,
        "original_line": 3,
        "created_at": "2026-12-25T00:00:00Z",
        "body": "Why?",
        "html_url": "https://github.com/o/r/pull/12",
    }


def test_the_gate_asks_all_three() -> None:
    """They're the first, the second and the fourth, as in the spec."""
    assert [unwrap(RULES[place][1]) for place in (0, 1, 3)] == [
        closes_an_approved_issue,
        every_check_passed,
        nothing_is_in_the_way,
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Closes #7",
        "It works.\n\nfixes: #7.",
        "RESOLVED o/r#7",
        "Close https://github.com/o/r/issues/7",
        "Closes O/R#7",
    ],
)
def test_an_issue_by_an_owner_is_approved(fake: FakeGitHub, text: str) -> None:
    """However GitHub lets a person write it."""
    set_issue(fake, 7)

    answer = judge_issue(fake, body=text)

    assert answer == Answer(YES, "It closes #7, which an owner of this repo wrote.")


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "See #7",
        "Encloses #7",
        "Closes 7",
        "Closes #0",
        "<!-- Closes #7 -->",
        "<!-- Closes #7",
        "```\nCloses #7\n```",
        "Write `Closes #7` here.",
    ],
)
def test_no_issue_is_a_no(fake: FakeGitHub, text: str | None) -> None:
    """A mention isn't enough, and neither are words GitHub ignores."""
    set_issue(fake, 7)

    answer = judge_issue(fake, body=text)

    assert answer == Answer(NO, NO_ISSUE)


@pytest.mark.parametrize("rights", ["write", "read", "none"])
def test_an_issue_that_says_it_is_approved_is_not(
    fake: FakeGitHub, rights: str
) -> None:
    """The issue's own words and its labels change nothing."""
    set_issue(fake, 7, rights, labels=[{"name": "approved"}])

    answer = closes_an_approved_issue(set_pull(fake), PULL)

    assert answer == Answer(NO, "Nobody who owns this repo wrote #7.")


@pytest.mark.parametrize("writer", [None, {"login": "writer7", "type": "Bot"}])
def test_an_issue_by_a_bot_or_by_nobody_is_not_approved(
    fake: FakeGitHub, writer: dict[str, str] | None
) -> None:
    """A stranger can make a bot file an issue."""
    set_issue(fake, 7, user=writer)

    assert closes_an_approved_issue(set_pull(fake), PULL).answer == NO


def test_one_bad_issue_among_good_ones_is_named(fake: FakeGitHub) -> None:
    """Merging would close all of them, the one in the title too."""
    set_issue(fake, 7)
    set_issue(fake, 8, state="closed")
    set_issue(fake, 9, "read")
    answer = judge_issue(
        fake, title="Blue, fixes #9", body="Closes #7, closes #8, closes a/b#3"
    )

    assert answer.answer == NO
    assert answer.reason == (
        "#3 is in another repo; #8 is closed already; "
        "nobody who owns this repo wrote #9."
    )


def test_an_issue_that_cannot_be_read_is_no_yes(fake: FakeGitHub) -> None:
    """The gate turns this into "not checked"."""
    with pytest.raises(GitHubError):
        closes_an_approved_issue(set_pull(fake), PULL)


def test_all_checks_passed(fake: FakeGitHub) -> None:
    """Both the checks and the workflow they belong to."""
    checks = [check_run("Tests"), check_run("Build")]
    client = set_checks(fake, checks, [workflow_run(1, "success")])

    assert every_check_passed(client, PULL) == Answer(YES, "All 2 checks passed.")


@pytest.mark.parametrize(
    "conclusion, word",
    [
        (None, "in_progress"),
        ("skipped", "skipped"),
        ("neutral", "neutral"),
        ("failure", "failure"),
        ("cancelled", "cancelled"),
    ],
)
def test_a_check_that_did_not_pass_is_named(
    fake: FakeGitHub, conclusion: str | None, word: str
) -> None:
    """Running, skipped and failed are all a no."""
    checks = [check_run("Tests"), check_run("Build", conclusion)]
    client = set_checks(fake, checks, [workflow_run(1, "success")])

    assert every_check_passed(client, PULL) == Answer(NO, f"Build is {word}.")


def test_no_checks_at_all_is_a_no(fake: FakeGitHub) -> None:
    """Nothing failed, because nothing ran."""
    assert every_check_passed(set_checks(fake, [], []), PULL) == Answer(NO, NOTHING_RAN)


def test_a_job_that_has_not_shown_up_yet_is_a_no(fake: FakeGitHub) -> None:
    """The first job passed, and the workflow still has one to start."""
    client = set_checks(fake, [check_run("Tests")], [workflow_run(1, None)])

    answer = every_check_passed(client, PULL)

    assert answer == Answer(NO, ".github/workflows/ci.yml is in_progress.")


def test_a_workflow_that_never_ran_is_missing(fake: FakeGitHub) -> None:
    """Only the main branch's workflows for pull requests are expected."""
    workflows = {
        "ci.yml": ON_PULLS,
        "deep.yaml": "on: [push, pull_request]\n",
        "deploy.yml": "on: push\n",
        "notes.md": ON_PULLS,
    }
    runs = [workflow_run(1, "success")]
    client = set_checks(fake, [check_run("Tests")], runs, workflows)

    answer = every_check_passed(client, PULL)

    assert answer == Answer(NO, ".github/workflows/deep.yaml is missing.")


@pytest.mark.parametrize(
    "text, is_expected",
    [
        ("on: pull_request\n", True),
        ("'on': [push, pull_request]\n", True),
        ("on: [\n  push,\n  pull_request\n]\njobs:\n", True),
        ("on:\n- pull_request\njobs:\n", True),
        ("on:\n  push:\n\n  pull_request:\n", True),
        ("{on: pull_request}\n", True),
        ("on: pull_request_target\n", False),
        ("on: push # not pull_request\n", False),
        ("on: push\njobs:\n  a:\n    if: github.event.pull_request\n", False),
    ],
)
def test_a_workflow_for_pull_requests_is_known_by_how_it_starts(
    fake: FakeGitHub, text: str, *, is_expected: bool
) -> None:
    """One that's overlooked could be missing, and nobody would know."""
    workflows = {"ci.yml": ON_PULLS, "more.yml": text}
    runs = [workflow_run(1, "success")]
    client = set_checks(fake, [check_run("Tests")], runs, workflows)

    assert (every_check_passed(client, PULL).answer == NO) is is_expected


def test_the_newest_run_of_a_workflow_counts(fake: FakeGitHub) -> None:
    """An older success doesn't cover for it, and nor does another commit's."""
    runs = [
        workflow_run(10, "failure"),
        workflow_run(9, "success"),
        workflow_run(11, "success", head_sha="cd" * 20),
    ]
    client = set_checks(fake, [check_run("Tests")], runs)

    answer = every_check_passed(client, PULL)

    assert answer == Answer(NO, ".github/workflows/ci.yml is failure.")


def test_a_repo_without_workflows_has_nothing_that_checks(fake: FakeGitHub) -> None:
    """Somebody could have posted the one check by hand."""
    client = set_checks(fake, [check_run("Tests")], [], {"deploy.yml": "on: push\n"})
    assert every_check_passed(client, PULL) == Answer(NO, NO_WORKFLOW)

    del fake.answers["GET", CONTENTS]
    assert every_check_passed(client, PULL) == Answer(NO, NO_WORKFLOW)

    fake.on("GET", CONTENTS, Reply(500, {"message": "Oops"}))
    with pytest.raises(GitHubError):
        every_check_passed(client, PULL)


def test_nothing_in_the_way(fake: FakeGitHub) -> None:
    """Open, no conflict, and the one comment has an answer."""
    client = set_state(fake, [line_comment(1, "ann"), line_comment(2, "o", answers=1)])

    assert nothing_is_in_the_way(client, PULL) == Answer(YES, CLEAN.format("main"))


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"state": "closed"}, "It's closed."),
        ({"state": "closed", "merged_at": "2026-12-25"}, "It's merged."),
        ({"draft": True}, "It's still a draft."),
        ({"base": {"ref": "beta"}}, "It goes into beta and not into main."),
        ({"mergeable": False}, "It has a conflict with main."),
        (
            {"mergeable": False, "draft": True},
            "It's still a draft; it has a conflict with main.",
        ),
    ],
)
def test_what_is_in_the_way_is_named(
    fake: FakeGitHub, changes: dict[str, Any], reason: str
) -> None:
    """Every problem at once, so one look is enough to fix them all."""
    assert nothing_is_in_the_way(set_state(fake, **changes), PULL) == Answer(NO, reason)


def test_a_conflict_that_github_has_not_looked_for_is_not_checked(
    fake: FakeGitHub,
) -> None:
    """GitHub works it out after somebody asks."""
    client = set_state(fake, mergeable=None)

    assert nothing_is_in_the_way(client, PULL) == Answer(NOT_CHECKED, STILL_COUNTING)


def test_a_comment_without_an_answer_is_a_no(fake: FakeGitHub) -> None:
    """The reason says where the first one is."""
    client = set_state(fake, [line_comment(1, "ann"), line_comment(2, "ben")])

    answer = nothing_is_in_the_way(client, PULL)

    assert answer.answer == NO
    assert answer.reason == (
        "2 comments on the code without an answer, the first in app/a.py."
    )


def test_a_push_in_the_middle_stops_the_rule(fake: FakeGitHub) -> None:
    """What it read would be about another commit."""
    with pytest.raises(MovedOnError):
        nothing_is_in_the_way(set_state(fake), PULL._replace(commit="cd" * 20))


def test_an_edit_in_the_middle_changes_no_answer(fake: FakeGitHub) -> None:
    """Every rule goes by the words that the gate read first, and none asks again."""
    set_issue(fake, 7)
    client = set_pull(fake)
    pull = find_pull(client, "o/r", 12)
    set_pull(fake, body="Closes #8")
    fake.received.clear()

    assert closes_an_approved_issue(client, pull).answer == YES
    assert PATH not in [request.path for request in fake.received]
