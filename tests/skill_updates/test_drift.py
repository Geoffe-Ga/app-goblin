"""The weekly check says which skills changed at their source, in one issue."""

import json
import shutil
from pathlib import Path

import pytest
import skill_drift
import sync_skills

from tests.epic.fake_repo import FakeRepo
from tests.test_skill_bundle import commit, git, read_lock, write

IN_STEP = "Every copy matches the newest skills at the source.\n"
MARKER = "<!-- goblin:skill-drift -->\n"


def change(source: Path, words: str = "newer") -> str:
    """Change alpha at the source, and return the commit."""
    write(source / ".claude/skills/alpha/SKILL.md", words.encode())
    return commit(source)


def catch_up(source: Path, sgsg: Path) -> None:
    """Copy the source's newest skills into sgsg."""
    skills = sgsg / "reference/skills"
    shutil.rmtree(skills)
    shutil.copytree(source / ".claude/skills", skills)
    commit(sgsg)


def look(app: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """Return what the check prints."""
    assert skill_drift.main([], root=app) == 0
    return capsys.readouterr().out


def report(app: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]) -> str:
    """Let the check keep the issue, and return its last line."""
    capsys.readouterr()
    code = skill_drift.main(["--issue-in", "o/r"], root=app, api=issues.fake.url)
    assert code == 0
    return capsys.readouterr().out.splitlines()[-1]


def test_copies_of_the_newest_skills_are_in_step(
    bundled: Path, source: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A change outside the skills folder isn't one."""
    capsys.readouterr()
    write(source / "README.md", b"words")
    commit(source)

    assert look(bundled, capsys) == IN_STEP


def test_names_each_file_that_differs(
    bundled: Path, source: Path, sgsg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Changed, new and removed files are told apart, and so are whole skills."""
    capsys.readouterr()
    skills = source / ".claude/skills"
    write(skills / "alpha/references/more.md", b"more")
    (skills / "alpha/scripts/run.sh").unlink()
    shutil.rmtree(skills / "beta")
    write(skills / "gamma/SKILL.md", b"a third skill")
    newer = change(source)
    catch_up(source, sgsg)
    write(source / "README.md", b"words")
    commit(source)

    expected = f"""\
Some copies no longer match the skills at {source}.

**Changed at the source**

- `alpha`: `SKILL.md`, `references/more.md` (new), `scripts/run.sh` (removed)

**No longer at the source**

- `beta`

**New there, and not bundled**

- `gamma`

To bring App Goblin's copies up to date, run this and open a pull request:

```
python3 scripts/sync_skills.py --commit {newer}
```

Take each skill that's gone out of plugin/skills.lock.json first.

A weekly check keeps this issue current, and closes it when nothing differs. \
If you close it yourself, it stays closed until something else changes.
"""

    assert look(bundled, capsys) == expected


def test_says_nothing_about_a_part_that_has_no_change(
    bundled: Path, source: Path, sgsg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One changed skill gives one list, and no word about skills that are gone."""
    capsys.readouterr()
    change(source)
    catch_up(source, sgsg)

    said = look(bundled, capsys)

    assert said.count("**") == 2
    assert "that's gone" not in said


def test_names_an_older_copy_in_sgsg_with_its_commit(
    bundled: Path, source: Path, sgsg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The newest commit that wrote those files is the one it came from."""
    write(sgsg / "reference/skills/README.md", b"not a skill")
    commit(sgsg)
    first = git(source, "log", "-1", "--format=%h of %cs")
    write(source / ".claude/skills/beta/more.md", b"another skill")
    commit(source)
    newer = change(source)
    sync_skills.main(["--commit", newer], root=bundled)
    capsys.readouterr()

    expected = f"""\
Some copies no longer match the skills at {source}.

**Older in sgsg**

- `alpha`, copied from commit {first}

To bring sgsg's copies up to date, run this beside a clone of it, then copy
`reference/skills` over `.claude/skills` there and open a pull request:

```
python3 scripts/sync_skills.py --into ../start_green_stay_green/reference \
--commit {newer}
```

A weekly check keeps"""
    assert look(bundled, capsys).startswith(expected)

    catch_up(source, sgsg)
    assert look(bundled, capsys) == IN_STEP


def test_knows_a_version_that_a_merge_made(
    bundled: Path, source: Path, sgsg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two branches change one skill, so only their merge holds the whole of it."""
    git(source, "checkout", "--quiet", "-b", "side")
    write(source / ".claude/skills/alpha/side.md", b"side")
    commit(source)
    git(source, "checkout", "--quiet", "-")
    change(source)
    git(source, "merge", "--quiet", "--no-edit", "side")
    merge = git(source, "log", "-1", "--format=%h of %cs")
    catch_up(source, sgsg)
    change(source, "newest")

    said = look(bundled, capsys)

    assert f"- `alpha`, copied from commit {merge}\n" in said


def test_names_a_skill_that_sgsg_changed_itself(
    bundled: Path, sgsg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It matches no version at the source, and neither does one that sgsg made."""
    capsys.readouterr()
    write(sgsg / "reference/skills/alpha/SKILL.md", b"edited")
    write(sgsg / "reference/skills/own/SKILL.md", b"made there")
    commit(sgsg)

    said = look(bundled, capsys)

    expected = """\
**Changed in sgsg, and not at the source**

- `alpha`
- `own`

Each of these was changed in sgsg itself. Bring the change to the source, so that \
every copy gets it, or take the source's version there.
"""
    assert expected in said
    assert "Older in sgsg" not in said
    assert "sync_skills" not in said


def test_can_read_local_clones(
    bundled: Path, source: Path, sgsg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both repos can be read from this computer before a change is pushed."""
    lock = read_lock(bundled) | {"source": "https://example.invalid/skills"}
    write(bundled / "plugin/skills.lock.json", json.dumps(lock).encode())
    capsys.readouterr()

    given = ["--source", str(source), "--sgsg", str(sgsg)]
    assert skill_drift.main(given, root=bundled) == 0
    assert capsys.readouterr().out == IN_STEP

    change(source)
    assert skill_drift.main(given, root=bundled) == 0
    said = capsys.readouterr().out
    assert "- `alpha`: `SKILL.md`\n" in said
    assert "- `alpha`, copied from commit " in said


def test_an_sgsg_without_skills_is_a_failure(
    bundled: Path, sgsg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """When its folder moves, the check says so and doesn't pass."""
    capsys.readouterr()
    git(sgsg, "mv", "reference", "moved")
    commit(sgsg)

    assert skill_drift.main([], root=bundled) == 1
    assert capsys.readouterr().err == "There are no skills in reference/skills.\n"


def test_a_file_name_cannot_work_as_markdown(
    bundled: Path, source: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A name at the source can't mention a person or start a line of its own."""
    capsys.readouterr()
    write(source / ".claude/skills/alpha/a`@someone\nb.md", b"x")
    commit(source)

    said = look(bundled, capsys)

    assert "- `alpha`: `a<backtick>@someone<U+000A>b.md` (new)\n" in said


def test_no_difference_means_no_issue(
    bundled: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing is filed, and nothing is changed."""
    assert report(bundled, issues, capsys) == "No issue is needed."
    assert not issues.fake.changes()


def test_two_runs_with_one_difference_leave_one_issue(
    bundled: Path, source: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The second run writes nothing, even after other work at the source."""
    change(source)
    said = look(bundled, capsys).removesuffix("\n").rpartition("source.\n")[2]
    assert report(bundled, issues, capsys) == "Opened issue #1."
    write(source / "README.md", b"words")
    commit(source)
    issues.issues[0]["body"] = issues.issues[0]["body"].replace("\n", "\r\n")

    assert report(bundled, issues, capsys) == "Issue #1 says this already."
    (issue,) = issues.issues
    assert issue["title"] == "The shared skills have changed at their source"
    assert issue["body"].replace("\r\n", "\n").startswith(MARKER)
    assert issue["body"].replace("\r\n", "\n").endswith(said)
    assert len(issues.fake.changes()) == 1


def test_another_difference_rewrites_the_open_issue(
    bundled: Path, source: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The issue names the commit to move to, so it follows the source."""
    change(source)
    report(bundled, issues, capsys)
    newer = change(source, "newest")

    assert report(bundled, issues, capsys) == "Rewrote issue #1."
    (issue,) = issues.issues
    assert issue["state"] == "open"
    assert newer in issue["body"]


def test_closes_the_issue_when_the_copies_are_in_step(
    bundled: Path, source: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same difference later on opens it again."""
    older = git(source, "rev-parse", "HEAD")
    change(source)
    report(bundled, issues, capsys)
    git(source, "revert", "--no-edit", "HEAD")

    assert report(bundled, issues, capsys) == "Closed issue #1."
    assert issues.issues[0]["state"] == "closed"
    assert issues.issues[0]["body"] == f"{MARKER}Every copy matches its source again."
    assert report(bundled, issues, capsys) == "Issue #1 says this already."

    git(source, "reset", "--quiet", "--hard", older)
    change(source)
    assert report(bundled, issues, capsys) == "Reopened issue #1."
    assert issues.issues[0]["state"] == "open"


def test_leaves_an_issue_closed_until_something_else_changes(
    bundled: Path, source: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person who closed it has heard about this difference."""
    change(source)
    report(bundled, issues, capsys)
    issues.issues[0]["state"] = "closed"

    assert report(bundled, issues, capsys) == "Issue #1 says this already."
    assert issues.issues[0]["state"] == "closed"

    change(source, "newest")
    assert report(bundled, issues, capsys) == "Reopened issue #1."


def test_closes_an_issue_that_someone_opened_again(
    bundled: Path, source: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says that nothing differs, so it can't stay open."""
    change(source)
    report(bundled, issues, capsys)
    git(source, "revert", "--no-edit", "HEAD")
    report(bundled, issues, capsys)
    issues.issues[0]["state"] = "open"

    assert report(bundled, issues, capsys) == "Closed issue #1."


def test_a_strangers_issue_is_not_the_one(
    bundled: Path, source: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Anyone can copy the hidden marker into an issue, and it counts for nothing."""
    issues.add(MARKER, author_association="NONE")
    change(source)

    assert report(bundled, issues, capsys) == "Opened issue #2."


def test_an_issue_whose_words_were_cleared_is_not_the_one(
    bundled: Path, source: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub sends null for those. The check files a new issue and goes on."""
    change(source)
    report(bundled, issues, capsys)
    issues.issues[0]["body"] = None

    assert report(bundled, issues, capsys) == "Opened issue #2."


def test_stops_without_a_key(
    bundled: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keeping the issue takes a key. Looking doesn't."""
    monkeypatch.delenv("GH_TOKEN")
    capsys.readouterr()

    assert look(bundled, capsys) == IN_STEP
    assert skill_drift.main(["--issue-in", "o/r"], root=bundled) == 1
    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"


@pytest.mark.parametrize("option", ["--source", "--sgsg"])
def test_a_repo_out_of_reach_is_a_failure(
    bundled: Path, issues: FakeRepo, capsys: pytest.CaptureFixture[str], option: str
) -> None:
    """It never passes for one that has nothing new, and the message names it."""
    nowhere = str(bundled / "nowhere")
    given = ["--issue-in", "o/r", option, nowhere]

    assert skill_drift.main(given, root=bundled, api=issues.fake.url) == 1
    problem = f"Can't read {nowhere}: git fetch failed: "
    assert capsys.readouterr().err.startswith(problem)
    assert not issues.fake.received
