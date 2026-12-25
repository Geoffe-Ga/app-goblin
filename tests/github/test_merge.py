"""Only the commit that was named can merge, and only when someone may ask."""

from typing import Any

import github
import pytest
from goblin.github.client import Client
from goblin.github.merge import Approval, Merge, merge_commit

from tests.github.fake import Answer, FakeGitHub
from tests.github.script import run

PULL = "/repos/o/r/pulls/7"
REVIEWED = "ab" * 20
NEWER = "cd" * 20
RESULT = "ef" * 20
COMMAND = ("merge", "o/r", "7", "--commit", REVIEWED, "--person-asked")


def set_pull(fake: FakeGitHub, commit: str = REVIEWED, **changes: Any) -> None:
    """Answer with a pull request whose branch ends at this commit."""
    pull = {
        "number": 7,
        "title": "Add x",
        "state": "open",
        "draft": False,
        "merged_at": None,
        "merge_commit_sha": None,
        "user": {"login": "owner"},
        "head": {"ref": "feat/x", "sha": commit, "repo": {"full_name": "o/r"}},
        "base": {"ref": "main"},
        "html_url": "https://github.com/o/r/pull/7",
    }
    fake.on("GET", PULL, Answer(body=pull | changes))


def refuse(fake: FakeGitHub, capsys: pytest.CaptureFixture[str]) -> str:
    """Run a merge that should be refused, and return the reason."""
    assert github.main(list(COMMAND), api=fake.url) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    return captured.err


def test_the_named_commit_is_merged(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub gets the commit too, so a push in the last second can't slip in."""
    set_pull(fake)
    fake.on("PUT", f"{PULL}/merge", Answer(body={"merged": True, "sha": RESULT}))

    answer = run(fake, capsys, *COMMAND)

    assert answer == {
        "number": 7,
        "merged": True,
        "reviewed": REVIEWED,
        "commit": RESULT,
        "before": False,
    }
    asked = {"sha": REVIEWED, "merge_method": "squash"}
    assert fake.changes() == [("PUT", f"{PULL}/merge", asked)]


@pytest.mark.parametrize("method", ["merge", "rebase"])
def test_a_repo_can_want_another_kind_of_merge(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], method: str
) -> None:
    """Some repos don't allow a squash."""
    set_pull(fake)
    fake.on("PUT", f"{PULL}/merge", Answer(body={"merged": True, "sha": RESULT}))

    run(fake, capsys, *COMMAND, "--method", method)

    ((_, _, asked),) = fake.changes()
    assert asked["merge_method"] == method


def test_a_branch_that_moved_on_is_refused(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The script names the commit that nobody reviewed."""
    set_pull(fake, NEWER)

    assert refuse(fake, capsys) == (
        f"Not merged. #7 is now at commit {NEWER}, "
        f"and the one you named is {REVIEWED}. Review the new one first.\n"
    )
    assert not fake.changes()


def test_a_push_during_the_merge_is_refused(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], monkeypatch: Any
) -> None:
    """GitHub answers 409 when the branch moved after the script looked."""
    set_pull(fake)
    moved = Answer(409, {"message": "Head branch was modified."})
    fake.on("PUT", f"{PULL}/merge", moved)
    look = fake.answer

    def push_after_the_first_look(request: Any) -> Answer:
        answer = look(request)
        set_pull(fake, NEWER)
        return answer

    monkeypatch.setattr(fake, "answer", push_after_the_first_look)

    assert f"#7 is now at commit {NEWER}" in refuse(fake, capsys)
    assert len(fake.changes()) == 1


def test_another_conflict_keeps_githubs_own_words(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A 409 with no new commit has some other cause."""
    set_pull(fake)
    fake.on("PUT", f"{PULL}/merge", Answer(409, {"message": "Try again."}))

    assert refuse(fake, capsys) == "GitHub answered 409: Try again.\n"


def test_a_pull_request_that_cannot_merge_says_why(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A conflict with main is GitHub's to explain."""
    set_pull(fake)
    no = Answer(405, {"message": "Pull Request is not mergeable"})
    fake.on("PUT", f"{PULL}/merge", no)

    reason = "GitHub answered 405: Pull Request is not mergeable\n"
    assert refuse(fake, capsys) == reason


@pytest.mark.parametrize("body", [{"merged": False, "sha": RESULT}, {}, None])
def test_only_a_clear_yes_counts_as_merged(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], body: object
) -> None:
    """An odd answer is never read as a merge."""
    set_pull(fake)
    fake.on("PUT", f"{PULL}/merge", Answer(body=body))

    assert "GitHub answered 200" in refuse(fake, capsys)


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"draft": True}, "Not merged. #7 is still a draft.\n"),
        ({"state": "closed"}, "Not merged. #7 is closed.\n"),
    ],
)
def test_a_draft_or_a_closed_one_is_left_alone(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, Any],
    reason: str,
) -> None:
    """Both mean that somebody decided to wait."""
    set_pull(fake, **changes)

    assert refuse(fake, capsys) == reason
    assert not fake.changes()


def test_a_closed_one_that_moved_on_is_closed(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A review of the new commit wouldn't help."""
    set_pull(fake, NEWER, state="closed")

    assert refuse(fake, capsys) == "Not merged. #7 is closed.\n"


def test_merging_twice_is_not_a_failure(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A thread that starts again can ask once more and learn it's done."""
    set_pull(
        fake,
        state="closed",
        merged_at="2026-12-25T00:00:00Z",
        merge_commit_sha=RESULT,
    )

    answer = run(fake, capsys, *COMMAND)

    assert (answer["merged"], answer["commit"], answer["before"]) == (
        True,
        RESULT,
        True,
    )
    assert not fake.changes()


def test_a_merge_of_another_commit_is_not_a_success(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Something nobody reviewed got in, and the person should hear it."""
    set_pull(fake, NEWER, state="closed", merged_at="2026-12-25T00:00:00Z")

    assert refuse(fake, capsys) == (
        f"#7 was already merged at commit {NEWER}, "
        f"and the one you named is {REVIEWED}. Tell the person.\n"
    )


@pytest.mark.parametrize(
    "command",
    [
        ["merge", "o/r", "7", "--commit", REVIEWED],
        ["merge", "o/r", "7", "--person-asked"],
        ["merge", "o/r", "7", "--person-asked", "--commit", REVIEWED[:7]],
    ],
    ids=["nobody asked", "no commit", "short commit"],
)
def test_a_merge_needs_a_full_commit_and_someone_who_asked(
    fake: FakeGitHub, command: list[str]
) -> None:
    """Leaving either out sends nothing."""
    with pytest.raises(SystemExit) as caught:
        github.main(command, api=fake.url)

    assert caught.value.code == 2
    assert not fake.received


def test_the_gate_merges_from_code(fake: FakeGitHub) -> None:
    """The gate calls the function itself, right after it says yes."""
    set_pull(fake)
    fake.on("PUT", f"{PULL}/merge", Answer(body={"merged": True, "sha": RESULT}))
    merge = Merge(7, REVIEWED, Approval.GATE)

    answer = merge_commit(Client("key", fake.url), "o/r", merge)

    assert answer["merged"] is True


def test_code_cannot_merge_without_an_approval() -> None:
    """A stray value isn't a yes from the gate or from a person."""
    with pytest.raises(TypeError, match="gate or a person"):
        Merge(7, REVIEWED, "gate")  # type: ignore[arg-type]
