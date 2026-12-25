"""A thread that loses its machine goes on where it was."""

from pathlib import Path

import pytest

from tests.lane.conftest import Ask
from tests.lane.fake_app import FakeApp
from tests.lane.test_open_and_merge import TEXT, options
from tests.lane.test_push import WORKFLOW, on_github
from tests.lane.test_step import PAUSE
from tests.safety.git_repo import STRIPE, Repo


def new_machine(clone: Repo, name: str = "second") -> Repo:
    """Clone the repo again, the way a new thread does."""
    folder = clone.root.with_name(name)
    folder.mkdir()
    other = Repo(folder)
    other.git("remote", "add", "origin", clone.git("remote", "get-url", "origin"))
    other.git("fetch", "--quiet", "origin")
    other.git("switch", "--quiet", "main")
    return other


def write(clone: Repo, name: str, text: str) -> None:
    """Change a file and leave it out of any commit."""
    (clone.root / name).write_text(text, encoding="utf-8")


def read(clone: Repo) -> dict[str, str]:
    """Return every file in the folder."""
    return {
        path.name: path.read_text(encoding="utf-8")
        for path in clone.root.iterdir()
        if path.is_file()
    }


def test_a_new_thread_finishes_what_the_last_one_began(
    filed: FakeApp, run: Ask, clone: Repo, tmp_path: Path
) -> None:
    """Killed between building and opening the pull request."""
    text = tmp_path / "text.md"
    text.write_text(TEXT, encoding="utf-8")
    clone.git("switch", "--quiet", "main")
    assert run("start", 2, "--folder", clone.root)["is_new"] is True
    clone.commit(test_py="assert BLUE\n")
    write(clone, "a.py", "BLUE = 1\n")
    write(clone, "README.md", "Hello, blue\n")
    run("save", "--folder", clone.root)

    other = new_machine(clone)
    found = run("step")
    assert (found["step"], found["started"]) == ("build", "lane/2-saved")
    assert "holds work on it already" in found["why"]
    started = run("start", 2, "--folder", other.root)
    assert started == {
        "branch": "lane/2",
        "is_new": False,
        "unfinished": 2,
        "passed_over": None,
    }
    assert read(other) == read(clone)
    assert other.git("log", "--format=%s", "-1") == "Change"

    other.commit()
    pushed = run("push", "--folder", other.root)
    run("open", *options(text))
    filed.pulls[0].commit = pushed["commit"]
    filed.pulls[0].pass_checks()
    run("merge", 101)
    assert run("step")["issue"] == 3
    assert not on_github(clone, "lane/2-saved")


def test_saving_leaves_the_folder_as_it_is(run: Ask, clone: Repo) -> None:
    """The branch, what was staged and what wasn't stay the same."""
    write(clone, "a.py", "BLUE = 1\n")
    write(clone, "README.md", "Hello, blue\n")
    clone.git("add", "a.py")
    before = clone.git("status", "--porcelain"), clone.git("rev-parse", "HEAD")

    answer = run("save", "--folder", clone.root)

    after = clone.git("status", "--porcelain"), clone.git("rev-parse", "HEAD")
    assert after == before
    assert on_github(clone, answer["saved"]) == answer["commit"]
    assert not on_github(clone)


def test_a_save_starts_no_check(run: Ask, clone: Repo) -> None:
    """It isn't on the branch of the pull request, and says so to GitHub."""
    answer = run("save", "--folder", clone.root)

    said = clone.git("log", "--format=%s", "-1", answer["commit"])
    assert said == "Saved work on #2 [skip ci]"


def test_each_save_replaces_the_last(run: Ask, clone: Repo) -> None:
    """A file that's gone is gone on the next machine too."""
    write(clone, "a.py", "BLUE = 1\n")
    run("save", "--folder", clone.root)
    (clone.root / "a.py").unlink()
    (clone.root / "README.md").unlink()
    write(clone, "b.py", "RED = 1\n")
    run("save", "--folder", clone.root)

    other = new_machine(clone)
    run("start", 2, "--folder", other.root)

    assert read(other) == {"b.py": "RED = 1\n"}


def test_a_key_isnt_saved_either(run: Ask, clone: Repo) -> None:
    """The branch is as public as the repo."""
    write(clone, "a.py", f'KEY = "{STRIPE}"\n')

    said = run("save", "--folder", clone.root, code=4)

    assert ("Stop. Don't push yet." in said, STRIPE in said) == (True, False)
    assert not on_github(clone, "lane/2-saved")


def test_a_workflow_that_isnt_safe_isnt_saved(run: Ask, clone: Repo) -> None:
    """It isn't in a commit yet, and it's checked all the same."""
    folder = clone.root / ".github/workflows"
    folder.mkdir(parents=True)
    unsafe = WORKFLOW.format("actions/checkout@v7")
    (folder / "ci.yml").write_text(unsafe, encoding="utf-8")

    assert "line 6" in run("save", "--folder", clone.root, code=4)
    assert not on_github(clone, "lane/2-saved")


def test_a_merge_leaves_no_saved_work_behind(
    filed: FakeApp, run: Ask, clone: Repo
) -> None:
    """The issue is done, so nobody goes on from there."""
    run("save", "--folder", clone.root)
    filed.pull(2).pass_checks()

    assert run("merge", 101)["left"] == []
    assert not on_github(clone, "lane/2-saved")


def test_a_branch_that_cant_be_taken_away_is_named(
    filed: FakeApp, run: Ask, clone: Repo
) -> None:
    """The merge is done by then, so it can't fail any more."""
    run("save", "--folder", clone.root)
    filed.pull(2).pass_checks()
    assert filed.origin
    filed.origin.git("config", "receive.denyDeletes", "true")

    assert run("merge", 101)["left"] == ["lane/2-saved"]


@pytest.mark.parametrize("command", ["save", "push"])
def test_work_from_another_thread_is_never_lost(
    run: Ask, clone: Repo, command: str
) -> None:
    """This clone never picked it up, so nothing replaces it."""
    write(clone, "a.py", "BLUE = 1\n")
    kept = run("save", "--folder", clone.root)["commit"]
    other = new_machine(clone)
    other.git("switch", "--quiet", "--create", "lane/2")
    other.commit(b_py="RED = 1\n")

    said = run(command, "--folder", other.root, code=4)

    assert 'Run "start"' in said
    assert on_github(clone, "lane/2-saved") == kept


def test_a_thread_killed_right_after_a_push_goes_by_the_push(
    run: Ask, clone: Repo
) -> None:
    """The saved work is older then, and the next push takes it away."""
    write(clone, "a.py", "BLUE = 1\n")
    saved = run("save", "--folder", clone.root)["commit"]
    clone.commit(a_py="BLUE = 2\n")
    clone.git("push", "--quiet", "origin", "lane/2")

    other = new_machine(clone)
    assert run("start", 2, "--folder", other.root)["passed_over"] == saved
    assert read(other)["a.py"] == "BLUE = 2\n"

    other.commit(b_py="RED = 1\n")
    run("push", "--folder", other.root)
    assert not on_github(clone, "lane/2-saved")
    run("save", "--folder", other.root)
    assert on_github(clone, "lane/2-saved")


def test_work_that_is_only_here_isnt_thrown_away(run: Ask, clone: Repo) -> None:
    """Starting again would lose it."""
    clone.commit(a_py="BLUE = 1\n")

    assert "GitHub doesn't have" in run("start", 2, "--folder", clone.root, code=4)
    write(clone, "a.py", "BLUE = 2\n")
    assert "Not in a commit: a.py." in run("start", 2, "--folder", clone.root, code=4)


def test_an_issue_with_a_name_that_starts_alike_is_another_one(
    run: Ask, clone: Repo
) -> None:
    """GitHub finds lane/20 for lane/2 as well."""
    clone.git("push", "--quiet", "origin", "HEAD:refs/heads/lane/20")
    assert run("step")["started"] is None

    clone.git("push", "--quiet", "origin", "HEAD:refs/heads/lane/2")
    assert run("step")["started"] == "lane/2"


def test_only_the_branch_of_an_issue_is_saved(run: Ask, clone: Repo) -> None:
    """Nobody would look for another one."""
    clone.git("switch", "--quiet", "--create", "blue")

    assert "named like lane/12" in run("save", "--folder", clone.root, code=4)


@pytest.mark.parametrize("issue, words", [(3, "It waits for #2"), (1, "isn't an open")])
def test_an_issue_that_cant_be_built_isnt_started(
    run: Ask, clone: Repo, issue: int, words: str
) -> None:
    """The branch would only get in the way."""
    assert words in run("start", issue, "--folder", clone.root, code=4)
    assert clone.git("branch", "--show-current") == "lane/2"


def test_a_paused_app_starts_nothing_and_finishes_what_is_open(
    filed: FakeApp, run: Ask, clone: Repo
) -> None:
    """A pull request that's under way can still be fixed on a new machine."""
    filed.add(**PAUSE)
    assert "The app is paused" in run("start", 2, "--folder", clone.root, code=4)

    filed.pull(2)
    assert run("start", 2, "--folder", clone.root)["branch"] == "lane/2"


def test_nothing_starts_beside_an_open_one(
    filed: FakeApp, run: Ask, clone: Repo
) -> None:
    """The refusal names the one to finish."""
    filed.pull(3)

    said = run("start", 2, "--folder", clone.root, code=4)

    assert "Pull request #101 is open and builds #3." in said
