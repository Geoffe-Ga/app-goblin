"""A branch gets one pull request, and nobody's comment on it is overlooked."""

from pathlib import Path
from typing import Any

import github
import pytest

from tests.github.fake import Answer, FakeGitHub, set_pages
from tests.github.script import run

PULLS = "/repos/o/r/pulls"
PULL = f"{PULLS}/7"
OF_BRANCH = "state=open&head=o%3Afeat%2Fx&"
COMMIT = "ab" * 20


@pytest.fixture(name="text")
def text_file(tmp_path: Path) -> str:
    """Write the text of a pull request to a file."""
    path = tmp_path / "body.md"
    path.write_text("Before: `x`.\n", encoding="utf-8")
    return str(path)


def pull(number: int = 7, **changes: Any) -> dict[str, Any]:
    """Make up a pull request as GitHub sends it."""
    return {
        "id": 9000 + number,
        "number": number,
        "title": "Add x",
        "state": "open",
        "draft": False,
        "merged_at": None,
        "body": "Words",
        "user": {"login": "owner"},
        "head": {"ref": "feat/x", "sha": COMMIT, "repo": {"full_name": "o/r"}},
        "base": {"ref": "main"},
        "mergeable": True,
        "labels": [{"id": 1, "name": "do-not-auto-merge"}],
        "changed_files": 2,
        "html_url": f"https://github.com/o/r/pull/{number}",
    } | changes


def short(number: int = 7, **changes: Any) -> dict[str, Any]:
    """Return what the script prints about a made-up pull request."""
    return {
        "number": number,
        "title": "Add x",
        "state": "open",
        "draft": False,
        "author": "owner",
        "branch": "feat/x",
        "from": "o/r",
        "commit": COMMIT,
        "base": "main",
        "url": f"https://github.com/o/r/pull/{number}",
    } | changes


def test_open_uses_the_default_branch(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """Most pull requests go to main, whatever a repo calls it."""
    repo = {"full_name": "o/r", "default_branch": "trunk", "private": False}
    fake.on("GET", "/repos/o/r", Answer(body=repo))
    set_pages(fake, PULLS, [], query=OF_BRANCH)
    fake.on("POST", PULLS, Answer(201, pull()))

    answer = run(
        fake,
        capsys,
        "pull",
        "open",
        "o/r",
        "feat/x",
        "--title",
        "Add x",
        "--body-file",
        text,
    )

    assert answer == short(created=True)
    content = {
        "title": "Add x",
        "body": "Before: `x`.\n",
        "head": "feat/x",
        "base": "trunk",
        "draft": False,
    }
    assert fake.changes() == [("POST", PULLS, content)]


def test_open_takes_another_base_and_a_draft(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """The repo isn't asked for a branch that was named."""
    set_pages(fake, PULLS, [], query=OF_BRANCH)
    fake.on("POST", PULLS, Answer(201, pull(draft=True)))

    answer = run(
        fake, capsys, "pull", "open", "o/r", "feat/x", "--title", "Add x",
        "--body-file", text, "--base", "next", "--draft",
    )  # fmt: skip

    assert answer["draft"] is True
    ((_, _, content),) = fake.changes()
    assert (content["base"], content["draft"]) == ("next", True)


def test_a_second_pull_request_for_a_branch_is_the_first(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """Running a step again never leaves two reviews of the same work."""
    theirs = {"ref": "feat/x", "sha": COMMIT, "repo": {"full_name": "fork/r"}}
    gone = {"ref": "feat/x", "sha": COMMIT, "repo": None}
    other = {"ref": "feat/y", "sha": COMMIT, "repo": {"full_name": "o/r"}}
    others = [pull(4, head=theirs), pull(5, head=gone), pull(6, head=other)]
    # GitHub drops a filter it can't read, so the script looks for itself.
    set_pages(fake, PULLS, [*others, pull(7)], query=OF_BRANCH)

    answer = run(
        fake,
        capsys,
        "pull",
        "open",
        "o/r",
        "feat/x",
        "--title",
        "New",
        "--body-file",
        text,
    )

    assert answer == short(created=False)
    assert not fake.changes()


def test_a_refused_pull_request_says_why(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """GitHub's first words are only "Validation Failed"."""
    set_pages(fake, PULLS, [], query=OF_BRANCH)
    problems = [
        {"message": "No commits between main and feat/x"},
        {"field": "head", "code": "invalid"},
        "in plain words",
        {"resource": "PullRequest"},
    ]
    refusal = {"message": "Validation Failed", "errors": problems}
    fake.on("POST", PULLS, Answer(422, refusal))
    command = ["pull", "open", "o/r", "feat/x", "--title", "x", "--body-file", text]

    assert github.main([*command, "--base", "main"], api=fake.url) == 1

    assert capsys.readouterr().err == (
        "GitHub answered 422: Validation Failed "
        "(No commits between main and feat/x; head: invalid; in plain words)\n"
    )


@pytest.mark.parametrize(
    "changes, state",
    [
        ({}, "open"),
        ({"state": "closed"}, "closed"),
        ({"state": "closed", "merged_at": "2026-12-25T00:00:00Z"}, "merged"),
    ],
)
def test_read_tells_merged_from_closed(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, Any],
    state: str,
) -> None:
    """GitHub calls both of them closed."""
    fake.on("GET", PULL, Answer(body=pull(**changes)))

    answer = run(fake, capsys, "pull", "read", "o/r", "7")

    assert answer == short(state=state) | {
        "body": "Words",
        "labels": ["do-not-auto-merge"],
        "mergeable": True,
        "files": 2,
    }


def test_read_copes_with_what_is_gone(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A deleted account and a deleted fork leave null behind."""
    head = {"ref": "feat/x", "sha": COMMIT, "repo": None}
    changes: dict[str, Any] = {"user": None, "body": None, "mergeable": None}
    fake.on("GET", PULL, Answer(body=pull(head=head, **changes)))

    answer = run(fake, capsys, "pull", "read", "o/r", "7")

    found = [answer[name] for name in ("author", "body", "mergeable", "from")]
    assert found == [None, "", None, None]


@pytest.mark.parametrize("options", [["--title", "New"], ["--body-file", "TEXT"]])
def test_edit_changes_only_what_was_named(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str, options: list[str]
) -> None:
    """A new title leaves the text alone, and the other way round."""
    fake.on("PATCH", PULL, Answer(body=pull(title="New")))
    filled = [text if option == "TEXT" else option for option in options]

    answer = run(fake, capsys, "pull", "edit", "o/r", "7", *filled)

    assert answer == short(title="New")
    changes = {"title": "New"} if "--title" in options else {"body": "Before: `x`.\n"}
    assert fake.changes() == [("PATCH", PULL, changes)]


@pytest.mark.parametrize(
    "command, route, before",
    [("draft", "convert_to_draft", False), ("ready", "ready_for_review", True)],
)
def test_a_draft_can_be_made_and_unmade(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    command: str,
    route: str,
    before: bool,
) -> None:
    """Only Duet has an address for this, because GitHub offers none."""
    fake.on("GET", PULL, Answer(body=pull(draft=before)))
    fake.on("POST", f"{PULL}/ccr/{route}", Answer(body={}))

    answer = run(fake, capsys, "pull", command, "o/r", "7")

    assert answer == short(draft=not before)
    assert fake.changes() == [("POST", f"{PULL}/ccr/{route}", None)]


@pytest.mark.parametrize("command, now", [("draft", True), ("ready", False)])
def test_a_draft_that_is_right_already_is_left_alone(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], command: str, now: bool
) -> None:
    """Asking twice does no harm."""
    fake.on("GET", PULL, Answer(body=pull(draft=now)))

    assert run(fake, capsys, "pull", command, "o/r", "7") == short(draft=now)
    assert not fake.changes()


def test_outside_duet_the_person_changes_a_draft(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The script says what to press, not that something wasn't found."""
    fake.on("GET", PULL, Answer(body=pull(draft=True)))

    assert github.main(["pull", "ready", "o/r", "7"], api=fake.url) == 1

    assert capsys.readouterr().err == (
        "This only works inside Duet. "
        'On GitHub, open the pull request and press "Ready for review".\n'
    )


def test_trouble_changing_a_draft_is_reported_as_it_is(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """An outage has nothing to do with being in Duet."""
    fake.on("GET", PULL, Answer(body=pull()))
    fake.on("POST", f"{PULL}/ccr/convert_to_draft", Answer(502, {"message": "Oops"}))

    assert github.main(["pull", "draft", "o/r", "7"], api=fake.url) == 1
    assert capsys.readouterr().err == "GitHub answered 502: Oops\n"


def test_files_lists_what_changed(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A renamed file shows its old name too."""
    counts = {"additions": 3, "deletions": 1}
    files = [
        {"filename": "a.py", "status": "modified"} | counts,
        {"filename": "c.py", "status": "renamed", "previous_filename": "b.py"} | counts,
    ]
    fake.on("GET", PULL, Answer(body=pull()))
    set_pages(fake, f"{PULL}/files", files)

    changed = {"added": 3, "removed": 1}
    assert run(fake, capsys, "pull", "files", "o/r", "7") == [
        {"file": "a.py", "was": None, "status": "modified"} | changed,
        {"file": "c.py", "was": "b.py", "status": "renamed"} | changed,
    ]


def test_a_missing_file_fails_the_run(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub stops a list of files at 3,000 without a word."""
    file = {"filename": "a.py", "status": "added", "additions": 1, "deletions": 0}
    fake.on("GET", PULL, Answer(body=pull(changed_files=3001)))
    set_pages(fake, f"{PULL}/files", [file])

    assert github.main(["pull", "files", "o/r", "7"], api=fake.url) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "GitHub counts 3001 files and sent 1" in captured.err


def comment(number: int, author: str | None = "reviewer", **more: Any) -> Any:
    """Make up a comment as GitHub sends it."""
    return {
        "id": number,
        "user": {"login": author, "type": "User"} if author else None,
        "author_association": "COLLABORATOR",
        "body": f"Words {number}",
        "created_at": f"2026-12-25T00:00:{number:02}Z",
        "updated_at": f"2026-12-25T00:00:{number:02}Z",
        "html_url": f"https://github.com/o/r/pull/7#{number}",
    } | more


def test_comments_holds_the_conversation_and_the_reviews(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub keeps them in two places, and a reader wants them in order."""
    talk = [comment(1), comment(5, None)]
    review = {"state": "CHANGES_REQUESTED", "submitted_at": "2026-12-25T00:00:03Z"}
    silent = {"state": "COMMENTED", "submitted_at": "2026-12-25T00:00:04Z"}
    waiting = {"state": "PENDING", "submitted_at": None}
    reviews = [
        comment(3, body="", **review),
        comment(4, body="", **silent),
        comment(6, **waiting),
    ]
    set_pages(fake, "/repos/o/r/issues/7/comments", talk)
    set_pages(fake, f"{PULL}/reviews", reviews)

    answer = run(fake, capsys, "pull", "comments", "o/r", "7")

    assert answer[0] == {
        "id": 1,
        "kind": "comment",
        "author": "reviewer",
        "trusted": True,
        "at": "2026-12-25T00:00:01Z",
        "edited": False,
        "body": "Words 1",
        "url": "https://github.com/o/r/pull/7#1",
    }
    # A review with no words and no decision only carries comments on lines.
    found = [(item["id"], item["kind"], item["author"]) for item in answer[1:]]
    assert found == [(3, "changes_requested", "reviewer"), (5, "comment", None)]


def test_comments_says_which_ones_were_edited(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Someone else can turn a review's no into a yes, and its author stays."""
    review = comment(3, state="APPROVED", submitted_at="2026-12-25T00:00:03Z")
    # GitHub doesn't send when a review last changed.
    del review["updated_at"]
    talk = [comment(1), comment(2, updated_at="2026-12-25T00:09:00Z")]
    set_pages(fake, "/repos/o/r/issues/7/comments", talk)
    set_pages(fake, f"{PULL}/reviews", [review])

    answer = run(fake, capsys, "pull", "comments", "o/r", "7")

    assert [said["edited"] for said in answer] == [False, True, None]


def on_line(number: int, author: str | None = "reviewer", **more: Any) -> Any:
    """Make up a comment on a line of code."""
    return comment(number, author, path="a.py", line=12, original_line=9) | more


@pytest.mark.parametrize(
    "thread, answered",
    [
        ([on_line(1)], False),
        ([on_line(1), on_line(2, "owner")], True),
        ([on_line(1), on_line(2, "helper")], True),
        # The reviewer asks again.
        ([on_line(1), on_line(2, "owner"), on_line(3)], False),
        ([on_line(1), on_line(2, "owner"), on_line(3), on_line(4, "owner")], True),
        # The reviewer only adds to their own comment.
        ([on_line(1), on_line(2)], False),
        # The goblin answers under the person's own name.
        ([on_line(1, "owner")], False),
        ([on_line(1, "owner"), on_line(2, "owner")], True),
        # A stranger can't answer for the people who work here.
        ([on_line(1), on_line(2, "x", author_association="NONE")], False),
        (
            [
                on_line(1),
                on_line(2, "owner"),
                on_line(3, "x", author_association="NONE"),
            ],
            True,
        ),
        ([on_line(1, None), on_line(2, None)], False),
    ],
)
def test_a_thread_is_answered_when_the_last_word_is_an_answer(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    thread: list[dict[str, Any]],
    answered: bool,
) -> None:
    """The merge gate asks for an answer to every comment on a line."""
    first, *replies = thread
    linked = [first, *(reply | {"in_reply_to_id": 1} for reply in replies)]
    fake.on("GET", PULL, Answer(body=pull()))
    set_pages(fake, f"{PULL}/comments", linked)

    (found,) = run(fake, capsys, "pull", "threads", "o/r", "7")

    assert found["answered"] is answered


def test_threads_names_the_file_and_line(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Line comments without an answer can be listed by themselves."""
    talk = [
        on_line(1),
        on_line(2, "owner", in_reply_to_id=1),
        # The line has changed since, so only the old number is left.
        on_line(3, line=None),
        # A comment on a whole file has no line at all.
        on_line(4, line=None, original_line=None, path="b.py"),
    ]
    fake.on("GET", PULL, Answer(body=pull()))
    set_pages(fake, f"{PULL}/comments", talk)

    everything = run(fake, capsys, "pull", "threads", "o/r", "7")
    open_ones = run(fake, capsys, "pull", "threads", "o/r", "7", "--unanswered")

    assert everything[0] == {
        "id": 1,
        "file": "a.py",
        "line": 12,
        "outdated": False,
        "answered": True,
        "comments": [
            {
                "author": author,
                "trusted": True,
                "at": f"2026-12-25T00:00:0{number}Z",
                "edited": False,
                "body": f"Words {number}",
                "url": f"https://github.com/o/r/pull/7#{number}",
                "id": number,
            }
            for number, author in ((1, "reviewer"), (2, "owner"))
        ],
    }
    places = [
        (thread["id"], thread["file"], thread["line"], thread["outdated"])
        for thread in open_ones
    ]
    assert places == [(3, "a.py", 9, True), (4, "b.py", None, False)]


def test_answer_replies_in_the_thread(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """In the conversation instead, the thread would still wait."""
    url = "https://github.com/o/r/pull/7#5"
    fake.on("POST", f"{PULL}/comments/1/replies", Answer(201, comment(5)))

    answer = run(fake, capsys, "pull", "answer", "o/r", "7", "1", "--body-file", text)

    assert answer == {"id": 5, "url": url}
    sent = ("POST", f"{PULL}/comments/1/replies", {"body": "Before: `x`.\n"})
    assert fake.changes() == [sent]


def test_an_answer_to_a_missing_thread_fails(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """A wrong id never turns into a new comment somewhere else."""
    repo = {"full_name": "o/r", "default_branch": "main", "private": False}
    fake.on("GET", "/repos/o/r", Answer(body=repo))
    command = ["pull", "answer", "o/r", "7", "1", "--body-file", text]

    assert github.main(command, api=fake.url) == 1
    assert capsys.readouterr().err == "GitHub answered 404: Not Found\n"


def test_an_edit_that_names_nothing_is_refused(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub calls an empty edit a success, so a slip would go unseen."""
    with pytest.raises(SystemExit) as caught:
        github.main(["pull", "edit", "o/r", "7"], api=fake.url)

    assert caught.value.code == 2
    assert "name what to change" in capsys.readouterr().err
    assert not fake.received


def test_a_branch_name_cannot_be_empty(fake: FakeGitHub, text: str) -> None:
    """An empty name would match every branch."""
    with pytest.raises(SystemExit) as caught:
        github.main(
            ["pull", "open", "o/r", "", "--title", "x", "--body-file", text],
            api=fake.url,
        )

    assert caught.value.code == 2
    assert not fake.received
