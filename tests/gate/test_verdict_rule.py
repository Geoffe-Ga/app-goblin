"""The newest trusted verdict decides, and nothing it suggests gets lost."""

from typing import Any

import merge_gate
import pytest
from goblin.gate import verdict_rule as rule
from goblin.gate.decide import RULES
from goblin.gate.parts import NO, YES, Answer
from goblin.gate.verdict_rule import (
    ALL_FILED,
    ASKS_FOR_CHANGES,
    LOOKS_GOOD,
    NOT_INSTALLED,
    read_suggestions,
    the_review_agrees,
)
from goblin.github.client import Client, GitHubError

from tests.gate.pull import COMMIT, PULL, set_pull
from tests.github.fake import Answer as Reply
from tests.github.fake import FakeGitHub, set_pages
from tests.review.test_trust import comment, run

CHECKED = "2026-01-01T00:00:00Z"
REVIEWS = "/repos/o/r/actions/workflows/claude-review.yml/runs"
LINK = "https://github.com/o/r/pull/12#issuecomment-5"
THREE = """I read all of it.

- This works.

**Suggestions, each worth its own issue**

1. `app/a.py:3`: the first thing.
   It has two lines.

   - And a list inside.
2. **The second thing** is short.
still the second.

3. The third thing.

**Minor, no action needed**

- Nothing to file here.

Nothing blocks this, and three follow-ups are worth it."""


def set_review(
    fake: FakeGitHub, comments: list[dict[str, Any]], runs: list[dict[str, Any]]
) -> Client:
    """Answer with these comments and these runs of the review."""
    ci = {"id": 3, "head_sha": COMMIT, "created_at": CHECKED}
    late = {"id": 4, "head_sha": COMMIT, "created_at": "2026-01-01T00:00:09Z"}
    asked = f"head_sha={COMMIT}&event=pull_request&"
    path = "/repos/o/r/actions/runs"
    set_pages(fake, path, [late, ci], query=asked, inside="workflow_runs")
    since = "created=%3E%3D2026-01-01T00%3A00%3A00Z&"
    set_pages(fake, REVIEWS, runs, query=since, inside="workflow_runs")
    set_pages(fake, "/repos/o/r/issues/12/comments", comments)
    return set_pull(fake)


def set_issues(fake: FakeGitHub, *issues: dict[str, Any]) -> None:
    """Answer with these issues in the repo."""
    query = "state=all&sort=created&direction=asc&"
    set_pages(fake, "/repos/o/r/issues", list(issues), query=query)


def issue(number: int, marker: str, association: str = "OWNER") -> dict[str, Any]:
    """Make up an issue that carries a marker."""
    return {
        "id": number,
        "number": number,
        "body": f"<!-- goblin:{marker} -->\n## Goal",
        "author_association": association,
        "user": {"login": "o", "type": "User"},
    }


def three_suggestions() -> dict[str, Any]:
    """Return the comment of a review that would like three things."""
    said = comment("COMMENTS", id=5, html_url=LINK)
    return said | {"body": said["body"].replace("Clear.", THREE)}


def test_the_gate_asks_it() -> None:
    """It's the third rule, as in the spec."""
    assert RULES[2][1] is the_review_agrees


def test_looks_good_is_a_yes(fake: FakeGitHub) -> None:
    """Nothing else is needed."""
    client = set_review(fake, [comment()], [run()])

    assert the_review_agrees(client, PULL) == Answer(YES, LOOKS_GOOD)


def test_asking_for_changes_is_a_no(fake: FakeGitHub) -> None:
    """The work goes back to fixing."""
    said = comment("CHANGES_REQUESTED")
    client = set_review(fake, [said], [run(conclusion="failure")])

    assert the_review_agrees(client, PULL) == Answer(NO, ASKS_FOR_CHANGES)


@pytest.mark.parametrize(
    "changes",
    [
        {"user": {"login": "stranger"}},
        {"updated_at": "2026-01-01T00:03:00Z"},
        {"commit": "cd" * 20},
    ],
    ids=["forged", "edited", "outdated"],
)
def test_a_verdict_that_does_not_count_is_a_no(
    fake: FakeGitHub, changes: dict[str, Any]
) -> None:
    """The reason says how to get one that does."""
    client = set_review(fake, [comment(**changes)], [run()])

    answer = the_review_agrees(client, PULL)

    assert answer.answer == NO
    assert answer.reason.endswith(
        'Ask for one more: open https://github.com/o/r/actions/runs/12 and press "'
        'Re-run all jobs", or push a new commit.'
    )


@pytest.mark.parametrize(
    "runs, start, end",
    [
        ([], "This commit has no review yet.", "when the checks pass."),
        (
            [run(status="queued", conclusion=None)],
            "A review of this commit is still running.",
            "push a new commit.",
        ),
        (
            [run(run_attempt=2)],
            "The newest review of this commit left no verdict.",
            "Push a new commit to get a new review.",
        ),
    ],
    ids=["none", "stuck", "asked twice"],
)
def test_no_verdict_says_what_helps(
    fake: FakeGitHub, runs: list[dict[str, Any]], start: str, end: str
) -> None:
    """Nobody waits for a review that won't come."""
    answer = the_review_agrees(set_review(fake, [], runs), PULL)

    assert answer.answer == NO
    assert answer.reason.startswith(start)
    assert answer.reason.endswith(end)


def test_a_commit_that_was_never_checked_has_no_review(fake: FakeGitHub) -> None:
    """The review runs after the checks, so there's nothing to look for."""
    client = set_review(fake, [comment()], [run()])
    asked = f"head_sha={COMMIT}&event=pull_request&"
    path = "/repos/o/r/actions/runs"
    set_pages(fake, path, [], query=asked, inside="workflow_runs")

    assert the_review_agrees(client, PULL).answer == NO


def test_a_repo_without_the_reviewer_says_so(fake: FakeGitHub) -> None:
    """GitHub knows no such workflow. Any other failure isn't an answer."""
    client = set_review(fake, [], [])
    address = next(path for _, path in fake.answers if path.startswith(REVIEWS))
    fake.on("GET", address, Reply(404, {"message": "Not Found"}))
    assert the_review_agrees(client, PULL) == Answer(NO, NOT_INSTALLED)

    fake.on("GET", address, Reply(500, {"message": "Oops"}))
    with pytest.raises(GitHubError):
        the_review_agrees(client, PULL)


def test_two_of_three_filed_is_a_no_that_names_the_third(fake: FakeGitHub) -> None:
    """Neither a stranger's issue nor one about another review stands for it."""
    client = set_review(fake, [three_suggestions()], [run()])
    set_issues(
        fake,
        issue(20, "review-5-1"),
        issue(21, "review-5-2"),
        issue(22, "review-5-3", association="NONE"),
        issue(23, "review-4-3"),
        issue(24, "none") | {"body": None},
    )

    answer = the_review_agrees(client, PULL)

    assert answer == Answer(
        NO,
        "The review suggests 3 things. Not filed as an issue yet: 1. The first is: "
        "The third thing.",
    )


def test_all_three_filed_is_a_yes(fake: FakeGitHub) -> None:
    """Then it merges, and the follow-ups wait their turn."""
    client = set_review(fake, [three_suggestions()], [run()])
    set_issues(fake, *(issue(20 + n, f"review-5-{n}") for n in (1, 2, 3)))

    assert the_review_agrees(client, PULL) == Answer(YES, ALL_FILED.format("3 things"))


def test_filing_leaves_out_what_is_filed(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Asking twice files nothing twice."""
    client = set_review(fake, [three_suggestions()], [run()])
    set_issues(fake, issue(20, "review-5-1"), issue(21, "review-5-3"))
    label = {"name": "review-follow-up", "color": "fbca04"}
    fake.on("GET", "/repos/o/r/labels/review-follow-up", Reply(body=label))
    made = {
        "number": 30,
        "title": "Follow up",
        "state": "open",
        "labels": [],
        "html_url": "https://github.com/o/r/issues/30",
    }
    fake.on("POST", "/repos/o/r/issues", Reply(201, made))

    code = merge_gate.main(["o/r", "12", "--file-comments"], api=client.api)

    assert code == merge_gate.NOT_SAFE
    assert capsys.readouterr().err == "Filed #30.\n"
    [sent] = [request.body for request in fake.received if request.method == "POST"]
    assert sent["title"] == (
        "Follow up on #12: The second thing is short. still the second."
    )
    assert sent["labels"] == ["review-follow-up"]
    assert sent["body"].startswith("<!-- goblin:review-5-2 -->\n## Goal\n")
    assert "\n> **The second thing** is short.\n> still the second.\n" in sent["body"]
    assert LINK in sent["body"]


@pytest.mark.parametrize("word", ["LGTM", "forged"])
def test_nothing_is_filed_without_a_trusted_verdict_that_suggests_it(
    fake: FakeGitHub, word: str
) -> None:
    """A stranger's comment can't fill the backlog."""
    said = three_suggestions() | {"user": {"login": "stranger"}}
    client = set_review(fake, [said if word == "forged" else comment()], [run()])

    assert not rule.file_suggestions(client, PULL)


def test_talk_around_the_verdict_is_passed_over(fake: FakeGitHub) -> None:
    """The suggestions come from the review's comment and no other."""
    talk = comment(id=6, body="Nice!")
    client = set_review(fake, [talk, three_suggestions()], [run()])
    set_issues(fake, *(issue(20 + n, f"review-5-{n}") for n in (1, 2, 3)))

    assert the_review_agrees(client, PULL).answer == YES


def test_when_all_is_filed_the_label_is_left_alone(fake: FakeGitHub) -> None:
    """Nothing is written when there's nothing to do."""
    client = set_review(fake, [three_suggestions()], [run()])
    set_issues(fake, *(issue(20 + n, f"review-5-{n}") for n in (1, 2, 3)))

    assert not rule.file_suggestions(client, PULL)
    assert {request.method for request in fake.received} == {"GET"}


def test_each_item_is_read_whole() -> None:
    """With the lines under it, and without the lists around it."""
    texts = [one.text for one in read_suggestions(three_suggestions())]

    assert texts == [
        "`app/a.py:3`: the first thing.\n   It has two lines.\n\n"
        "   - And a list inside.",
        "**The second thing** is short.\nstill the second.",
        "The third thing.",
    ]


@pytest.mark.parametrize(
    "heading",
    [
        "### Suggestions (each worth its own issue)",
        "**Comments, each worth its own issue:**",
        "None of these blocks the merge. Each deserves its own issue:",
        "## Suggestions to file as issues",
        "**Follow-ups**",
    ],
)
def test_the_reviewers_ways_to_open_the_list(heading: str) -> None:
    """All of these come from real reviews."""
    body = f"- It works.\n\n{heading}\n- One.\n- Two.\n\nDone.\n\n## Verdict: COMMENTS"
    said = {"id": 5, "html_url": LINK, "body": body}

    assert [one.text for one in read_suggestions(said)] == ["One.", "Two."]


def test_a_review_without_such_a_list_is_one_suggestion() -> None:
    """Better one wide issue than a remark that nobody sees again."""
    body = "You could rename it.\r\n\r\nFine.\r\n\r\n## Verdict: COMMENTS\r\n"
    said = {"id": 5, "html_url": LINK, "body": body}

    [only] = read_suggestions(said)

    assert only.text == "You could rename it.\n\nFine."
    assert only.marker == "review-5-1"


def test_a_long_suggestion_is_cut_for_a_title() -> None:
    """And it stays on one line."""
    one = rule.Suggestion("review-5-1", "**Long** `name_of`\n" + "word " * 50, LINK)

    assert one.short(20) == "Long name_of word wo..."
