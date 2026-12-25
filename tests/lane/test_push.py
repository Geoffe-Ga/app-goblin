"""One push a round, and nothing goes out that wasn't checked."""

from pathlib import Path

import pytest
from goblin.lane.clone import refuse_other_repo

from tests.gate.test_rules import check_run, line_comment
from tests.lane.conftest import Ask
from tests.lane.fake_app import FakeApp
from tests.safety.test_secrets import STRIPE, Repo

PINNED = f"actions/checkout@{'ab' * 20} # v7.0.1"
WORKFLOW = """\
"on": push
jobs:
  tests:
    runs-on: ubuntu-latest
    steps:
      - uses: {}
"""


def on_github(clone: Repo, branch: str = "lane/2") -> str:
    """Return the commit that GitHub has for a branch, or nothing."""
    return clone.git("ls-remote", "origin", f"refs/heads/{branch}").partition("\t")[0]


def add_workflow(clone: Repo, action: str) -> None:
    """Commit a workflow that uses an outside action."""
    folder = clone.root / ".github/workflows"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ci.yml").write_text(WORKFLOW.format(action), encoding="utf-8")
    clone.commit()


def test_the_branch_goes_out_with_every_commit(run: Ask, clone: Repo) -> None:
    """The answer names the commit that the pull request will be at."""
    clone.commit(a_py="BLUE = 1\n")
    clone.commit(b_py="RED = 1\n")

    answer = run("push", "--folder", clone.root)

    assert answer == {
        "pushed": True,
        "branch": "lane/2",
        "commit": clone.git("rev-parse", "HEAD"),
        "unanswered": [],
    }
    assert on_github(clone) == answer["commit"]


def test_three_comments_lead_to_one_push(filed: FakeApp, run: Ask, clone: Repo) -> None:
    """The first push starts a round, and until it's over there's no other."""
    clone.commit(a_py="BLUE = 1\n")
    first = run("push", "--folder", clone.root)["commit"]
    pull = filed.pull(2)
    pull.commit = first

    clone.commit(a_py="BLUE = 2\n")
    assert "still looking" in run("push", "--folder", clone.root, code=4)
    pull.checks = [check_run("Tests", None)]
    assert "still looking" in run("push", "--folder", clone.root, code=4)
    pull.pass_checks("running")
    assert "still looking" in run("push", "--folder", clone.root, code=4)
    assert on_github(clone) == pull.commit

    pull.pass_checks("CHANGES_REQUESTED")
    pull.comments = [line_comment(number, "ann") for number in (1, 2, 3)]
    clone.commit(b_py="RED = 1\n")
    clone.commit(c_py="GREEN = 1\n")
    answer = run("push", "--folder", clone.root)

    assert (answer["pushed"], answer["unanswered"]) == (True, [1, 2, 3])
    assert on_github(clone) == clone.git("rev-parse", "HEAD")


@pytest.mark.parametrize("review", ["broken", None])
def test_a_round_that_ended_without_a_review_is_over(
    filed: FakeApp, run: Ask, clone: Repo, review: str | None
) -> None:
    """No review comes after a failed check, or after one that broke off."""
    pull = filed.pull(2)
    pull.pass_checks(review)
    if not review:
        pull.checks = [check_run("Tests", "failure")]
    clone.commit(a_py="BLUE = 2\n")

    assert run("push", "--folder", clone.root)["pushed"]


def test_a_pull_request_that_can_merge_isnt_pushed_to(
    filed: FakeApp, run: Ask, clone: Repo
) -> None:
    """It would throw a good review away."""
    filed.pull(2).pass_checks()
    clone.commit(a_py="BLUE = 2\n")

    assert "ready to merge" in run("push", "--folder", clone.root, code=4)


def test_pushing_twice_changes_nothing(filed: FakeApp, run: Ask, clone: Repo) -> None:
    """A thread that isn't sure can run it again, whatever GitHub is doing."""
    clone.commit(a_py="BLUE = 1\n")
    first = run("push", "--folder", clone.root)

    again = first | {"pushed": False}
    assert run("push", "--folder", clone.root) == again
    pull = filed.pull(2)
    pull.commit = first["commit"]
    assert run("push", "--folder", clone.root) == again
    pull.pass_checks()
    assert run("push", "--folder", clone.root) == again


def test_what_isnt_in_a_commit_stops_the_push(run: Ask, clone: Repo) -> None:
    """Otherwise a second push has to bring it."""
    clone.commit(a_py="BLUE = 1\n")
    (clone.root / "a.py").write_text("BLUE = 2\n", encoding="utf-8")
    (clone.root / "forgotten.py").write_text("RED = 1\n", encoding="utf-8")

    said = run("push", "--folder", clone.root, code=4)

    assert "a.py, forgotten.py" in said
    assert not on_github(clone)


def test_a_key_stays_home_until_the_person_settles_it(run: Ask, clone: Repo) -> None:
    """It counts in an older commit too, and is never shown."""
    place = clone.commit(a_py=f'KEY = "{STRIPE}"\n')
    clone.commit(b_py="BLUE = 1\n")

    said = run("push", "--folder", clone.root, code=4)

    assert (place in said, STRIPE in said) == (True, False)
    assert not on_github(clone)
    settled = ("--settled", f"{place}:a.py:1")
    assert run("push", "--folder", clone.root, *settled)["pushed"]


@pytest.mark.parametrize(
    "action, words",
    [
        ("actions/checkout@v7", "line 6"),
        (f"{PINNED}\n    if: &here true", "couldn't be read"),
    ],
)
def test_a_changed_workflow_is_checked(
    run: Ask, clone: Repo, action: str, words: str
) -> None:
    """An action that isn't pinned can become another one overnight."""
    add_workflow(clone, action)

    assert words in run("push", "--folder", clone.root, code=4)
    assert not on_github(clone)


def test_a_workflow_with_a_pinned_action_goes_out(run: Ask, clone: Repo) -> None:
    """One that goes away has nothing to check."""
    add_workflow(clone, PINNED)
    assert run("push", "--folder", clone.root)["pushed"]
    clone.git("push", "--quiet", "origin", "HEAD:main")

    (clone.root / ".github/workflows/ci.yml").unlink()
    clone.commit()
    assert run("push", "--folder", clone.root)["pushed"]


def test_a_workflow_from_before_doesnt_stop_the_push(run: Ask, clone: Repo) -> None:
    """This push didn't change it, so it isn't what's judged here."""
    add_workflow(clone, "actions/checkout@v7")
    clone.git("push", "--quiet", "origin", "HEAD:main")
    clone.commit(a_py="BLUE = 1\n")

    assert run("push", "--folder", clone.root)["pushed"]


@pytest.mark.parametrize("where", ["main", "--detach"])
def test_only_a_branch_of_its_own_is_pushed(run: Ask, clone: Repo, where: str) -> None:
    """The main branch changes through the gate alone."""
    clone.git("switch", "--quiet", where)
    clone.commit(a_py="BLUE = 1\n")

    assert "straight to main" in run("push", "--folder", clone.root, code=4)
    assert on_github(clone, "main") != clone.git("rev-parse", "HEAD")


@pytest.mark.parametrize("kind", ["", "--push"])
@pytest.mark.parametrize(
    "address",
    [
        "https://github.com/o/another.git",
        "https://example.com/o/r",
        "https://github.com:x@example.com/o/r",
        "git@example.com:o/r.git",
        "ssh://git@example.com:22/o/r",
    ],
)
def test_another_repos_clone_isnt_pushed(
    run: Ask, clone: Repo, address: str, kind: str
) -> None:
    """The checks above looked at a different repo."""
    here = clone.git("remote", "get-url", "origin").strip()
    clone.git("remote", "set-url", "--push", "origin", here)
    clone.git("remote", "set-url", *filter(None, [kind]), "origin", address)

    assert "another repo than o/r" in run("push", "--folder", clone.root, code=4)


@pytest.mark.parametrize(
    "address",
    [
        "https://github.com/o/r",
        "https://ann@GitHub.com/O/r.git/",
        "git@github.com:o/r.git",
        "ssh://git@ssh.github.com:443/o/r.git",
        "http://127.0.0.1:8080/git/o/r",
        "file:///home/me/o/r",
        "../o/r",
    ],
)
def test_the_repos_own_address_is_fine(clone: Repo, address: str) -> None:
    """GitHub has more than one, and some machines have their own way there."""
    clone.git("remote", "set-url", "origin", address)

    refuse_other_repo("o/r", clone.root)


def test_somebody_elses_commits_arent_pushed_over(
    run: Ask, clone: Repo, tmp_path: Path
) -> None:
    """The branch on GitHub keeps them, and the thread is told."""
    clone.commit(a_py="BLUE = 1\n")
    run("push", "--folder", clone.root)
    theirs = clone.commit(a_py="BLUE = 2\n")
    clone.git("push", "--quiet", "origin", "lane/2")
    clone.git("reset", "--quiet", "--hard", "HEAD~1")
    clone.commit(b_py="RED = 1\n")

    said = run("push", "--folder", clone.root, code=4)

    assert "never push over them" in said
    assert on_github(clone).startswith(theirs)


def test_a_folder_that_isnt_a_repo_is_named_as_the_reason(
    run: Ask, tmp_path: Path
) -> None:
    """Nothing was checked, so nothing goes out."""
    assert "git couldn't read" in run("push", "--folder", tmp_path, code=4)
