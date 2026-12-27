"""The plugin's skills are copied from one pinned commit of their source."""

import ast
import errno
import hashlib
import json
import os
import re
import subprocess  # nosec B404 - runs git on repos made here
from pathlib import Path
from typing import Any

import check_skill_bundle
import pytest
import sync_skills
import yaml

ROOT = Path(__file__).parent.parent
MOVED_TO_THE_HELPER = {
    "address-feedback",
    "await-claude-review",
    "ci-debugging",
    "flare",
    "git-workflow",
    "scan-issue-writer",
    "spec-decomposition",
    "stay-green",
}
BUNDLED_AS_THEY_ARE = {
    "architectural-decisions",
    "comprehensive-pr-review",
    "decide",
    "drain",
    "file-naming-conventions",
    "max-quality-no-shortcuts",
    "prompt-engineering",
    "scope-slider",
    "security",
    "testing",
    "tracer-code",
}
LOCK = '{"source": %s, "commit": %s, "skills": %s, "left_out": %s}'
SKILL = "---\nname: {name}\ndescription: A test skill\n---\n"


def git(repo: Path, *args: str) -> str:
    """Run git in a test repo, untouched by the settings of this computer."""
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    plain = ["-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
    result = subprocess.run(  # nosec B603 B607 - fixed command
        ["git", "-C", str(repo), *identity, *plain, *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def commit(repo: Path) -> str:
    """Commit everything in a repo and return the commit."""
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "--message", "x")
    return git(repo, "rev-parse", "HEAD")


def write(path: Path, content: bytes) -> None:
    """Write a file and the folders above it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def snapshot(folder: Path) -> dict[str, bytes]:
    """Return every file under a folder with its bytes."""
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def read_lock(app: Path) -> dict[str, Any]:
    """Return the app's lock file."""
    lock: dict[str, Any] = json.loads(
        (app / "plugin" / "skills.lock.json").read_text(encoding="utf-8")
    )
    return lock


@pytest.fixture(name="source")
def make_source(tmp_path: Path) -> Path:
    """Make a skills repo: alpha has a script and odd line endings, beta doesn't."""
    repo = tmp_path / "source"
    skills = repo / ".claude" / "skills"
    write(skills / "alpha" / "SKILL.md", SKILL.format(name="alpha").encode())
    write(skills / "alpha" / "scripts" / "run.sh", b"#!/bin/sh\r\n\xff")
    (skills / "alpha" / "scripts" / "run.sh").chmod(0o755)
    write(skills / "beta" / "SKILL.md", SKILL.format(name="beta").encode())
    write(skills / "not-a-skill" / "notes.md", b"no SKILL.md here")
    git(tmp_path, "init", "--quiet", str(repo))
    commit(repo)
    return repo


@pytest.fixture(name="app")
def make_app(tmp_path: Path, source: Path) -> Path:
    """Make an app with one skill of its own and a lock that lists none."""
    app = tmp_path / "app"
    write(app / "plugin" / "skills" / "own" / "SKILL.md", b"ours")
    lock = {"source": str(source), "commit": git(source, "rev-parse", "HEAD")}
    write(
        app / "plugin" / "skills.lock.json",
        json.dumps(lock | {"skills": {}, "left_out": []}).encode(),
    )
    return app


def test_the_lock_here_can_be_read() -> None:
    """The lock names the source, one full commit and sorted skills."""
    lock = sync_skills.read_lock(ROOT / "plugin" / "skills.lock.json")

    assert lock.source == "https://github.com/Geoffe-Ga/well-worn-tools"
    assert list(lock.skills) == sorted(lock.skills)
    assert lock.left_out
    assert not {*lock.left_out} & {*lock.skills}


def description(skill: Path) -> str:
    """Return what Claude reads when it decides whether to use a skill."""
    _, frontmatter, _ = (
        (skill / "SKILL.md").read_text(encoding="utf-8").split("---\n", 2)
    )
    return str(yaml.safe_load(frontmatter)["description"])


def test_the_plugin_carries_the_shared_skills() -> None:
    """They're in the lock and on disk."""
    lock = sync_skills.read_lock(ROOT / "plugin" / "skills.lock.json")

    assert set(lock.skills) >= BUNDLED_AS_THEY_ARE | MOVED_TO_THE_HELPER
    assert all((ROOT / "plugin" / "skills" / name).is_dir() for name in lock.skills)


def test_the_two_drains_send_people_to_each_other() -> None:
    """Both could answer to "drain", and only one asks for the yes to a plan."""
    skills = ROOT / "plugin" / "skills"
    many = (skills / "drain" / "SKILL.md").read_text(encoding="utf-8")
    one = (skills / "drain-lane" / "SKILL.md").read_text(encoding="utf-8")

    assert "is built with `drain-lane` instead" in many.split("\n## ")[0]
    assert "in any other repo, use the `drain` skill" in one.split("\n## ")[0]


def test_drain_still_merges_nothing_where_nobody_reviews() -> None:
    """It's a copy, so a sync could bring in a text without this limit."""
    skill = ROOT / "plugin" / "skills" / "drain" / "SKILL.md"
    parts = skill.read_text(encoding="utf-8").split("\n## ")
    (before_a_merge,) = (part for part in parts if part.startswith("Before a merge"))

    assert "A gate that you couldn't check isn't met." in before_a_merge
    assert "In a repo with no reviewer nothing gets past the last one" in before_a_merge


def test_no_step_of_an_app_leads_to_the_other_drain() -> None:
    """It doesn't check the person's yes to the plan, and has no gate of its own."""
    folder = ROOT / "plugin" / "scripts" / "goblin" / "state"
    words = [
        node.value
        for path in folder.glob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]

    assert "drain-lane" in words
    # A step can also name it in the middle of a sentence.
    assert not [each for each in words if re.search(r"\bdrain\b(?!-lane)", each)]


def test_only_copies_keep_scripts_in_their_own_folder() -> None:
    """The checks here skip those, so the plugin's own go in plugin/scripts."""
    lock = sync_skills.read_lock(ROOT / "plugin" / "skills.lock.json")
    folders = {path.parent.name for path in (ROOT / "plugin").glob("skills/*/scripts")}

    assert folders <= set(lock.skills)
    assert {path.parent for path in (ROOT / "plugin" / "skills").rglob("*.py")} <= {
        ROOT / "plugin" / "skills" / name / "scripts" for name in lock.skills
    }


@pytest.mark.parametrize("name", sorted(BUNDLED_AS_THEY_ARE | MOVED_TO_THE_HELPER))
def test_a_description_opens_on_its_trigger_words(name: str) -> None:
    """A long list of skills is cut from the end, so the triggers come first."""
    assert description(ROOT / "plugin" / "skills" / name).startswith("Use when ")


def test_all_descriptions_fit_the_room_claude_gives_them() -> None:
    """Past about 8,000 characters, Claude starts dropping descriptions."""
    skills = [path.parent for path in (ROOT / "plugin" / "skills").glob("*/SKILL.md")]

    assert sum(len(description(skill)) for skill in skills) < 8000


def test_copies_exact_bytes_and_records_every_fingerprint(
    app: Path, source: Path
) -> None:
    """What arrives is what the commit holds, with a SHA-256 for each file."""
    assert sync_skills.main(["--add", "beta", "alpha"], root=app) == 0

    original = source / ".claude" / "skills"
    copies = app / "plugin" / "skills"
    assert snapshot(copies / "alpha") == snapshot(original / "alpha")
    assert (copies / "alpha" / "scripts" / "run.sh").stat().st_mode & 0o111
    assert not (copies / "alpha" / "SKILL.md").stat().st_mode & 0o111
    lock = read_lock(app)
    assert list(lock["skills"]) == ["alpha", "beta"]
    assert lock["left_out"] == ["not-a-skill"]
    assert lock["skills"]["alpha"] == {
        name: hashlib.sha256(content).hexdigest()
        for name, content in snapshot(original / "alpha").items()
    }


def test_a_second_run_changes_nothing(app: Path) -> None:
    """Running it again, with or without the names, leaves every byte alone."""
    sync_skills.main(["--add", "alpha", "beta"], root=app)
    first = snapshot(app)

    assert sync_skills.main([], root=app) == 0
    assert sync_skills.main(["--add", "alpha"], root=app) == 0
    assert snapshot(app) == first


def test_repairs_a_copy_that_was_edited(app: Path) -> None:
    """A changed file, a missing file and an extra file are all put right."""
    sync_skills.main(["--add", "alpha"], root=app)
    first = snapshot(app)
    alpha = app / "plugin" / "skills" / "alpha"
    (alpha / "SKILL.md").write_bytes(b"edited")
    (alpha / "scripts" / "run.sh").unlink()
    (alpha / "extra.md").write_bytes(b"extra")

    assert sync_skills.main([], root=app) == 0
    assert snapshot(app) == first


def test_reads_the_pinned_commit_until_told_to_move(app: Path, source: Path) -> None:
    """New work at the source arrives only when the pin moves."""
    sync_skills.main(["--add", "alpha"], root=app)
    write(source / ".claude" / "skills" / "alpha" / "SKILL.md", b"newer")
    git(source, "rm", "--quiet", ".claude/skills/alpha/scripts/run.sh")
    newer = commit(source)
    copy = app / "plugin" / "skills" / "alpha"

    sync_skills.main([], root=app)
    assert (copy / "SKILL.md").read_bytes() != b"newer"

    assert sync_skills.main(["--commit", newer], root=app) == 0
    assert snapshot(copy) == {"SKILL.md": b"newer"}
    assert read_lock(app)["commit"] == newer


def test_can_read_a_local_clone_without_recording_it(
    app: Path, source: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--source takes a path from where you stand and never reaches the lock."""
    lock = read_lock(app) | {"source": "https://example.invalid/skills"}
    write(app / "plugin" / "skills.lock.json", json.dumps(lock).encode())
    monkeypatch.chdir(source.parent)

    assert sync_skills.main(["--source", "./source", "--add", "beta"], root=app) == 0
    assert read_lock(app)["source"] == "https://example.invalid/skills"


def test_can_fill_another_folder_by_its_own_lock(app: Path, source: Path) -> None:
    """sgsg keeps its copies in a folder of its own, made by this same script."""
    reference = app / "reference"
    lock: dict[str, Any] = read_lock(app) | {"skills": {"alpha": {}}}
    write(reference / "skills.lock.json", json.dumps(lock).encode())
    write(reference / "skills" / "own" / "SKILL.md", b"theirs")
    plugin = snapshot(app / "plugin")

    assert sync_skills.main(["--into", str(reference)], root=app) == 0

    copies = snapshot(reference / "skills" / "alpha")
    assert copies == snapshot(source / ".claude" / "skills" / "alpha")
    assert (reference / "skills" / "own" / "SKILL.md").read_bytes() == b"theirs"
    filled = json.loads((reference / "skills.lock.json").read_text(encoding="utf-8"))
    assert filled["skills"]["alpha"].keys() == copies.keys()
    assert snapshot(app / "plugin") == plugin


@pytest.mark.parametrize(
    "arguments, problem",
    [
        (["--add", "alpha", "gamma"], "gamma isn't a skill at"),
        (["--add", "alpha", "not-a-skill"], "not-a-skill isn't a skill at"),
        (["--add", "alpha", "../beta"], "'../beta' isn't a skill name"),
        (["--add", "alpha", "own"], "own is one of the folder's own skills"),
        (["--add", "alpha", "--commit", "main"], "'main' isn't a full commit"),
        (["--add", "alpha", "--commit", "0" * 40], "Can't get commit 0000"),
        (["--add", "alpha", "--source", "nowhere"], "Can't get commit"),
    ],
)
def test_a_problem_stops_it_before_anything_is_written(
    app: Path, capsys: pytest.CaptureFixture[str], arguments: list[str], problem: str
) -> None:
    """One bad name or commit leaves every file as it was, and says why."""
    first = snapshot(app)

    assert sync_skills.main(arguments, root=app) == 1
    assert problem in capsys.readouterr().err
    assert snapshot(app) == first


def test_refuses_a_link(
    app: Path, source: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A link could point outside the plugin once it's installed."""
    (source / ".claude" / "skills" / "beta" / "link").symlink_to("/etc/passwd")
    linked = commit(source)
    first = snapshot(app)

    assert sync_skills.main(["--add", "beta", "--commit", linked], root=app) == 1
    assert "beta/link is a link" in capsys.readouterr().err
    assert snapshot(app) == first


def test_refuses_a_submodule_by_its_name(
    app: Path, source: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A submodule holds no files of its own, so there's nothing to copy."""
    entry = f"160000,{git(source, 'rev-parse', 'HEAD')},.claude/skills/beta/kit"
    git(source, "update-index", "--add", "--cacheinfo", entry)
    git(source, "commit", "--quiet", "--message", "x")
    linked = git(source, "rev-parse", "HEAD")

    assert sync_skills.main(["--add", "beta", "--commit", linked], root=app) == 1
    assert "beta/kit is a submodule" in capsys.readouterr().err


@pytest.mark.parametrize("address", ["ssh://git@example.invalid/x", "ext::true"])
def test_fetches_only_over_https_or_from_here(
    app: Path, capsys: pytest.CaptureFixture[str], address: str
) -> None:
    """An address in a changed lock can't make git start another program."""
    lock = read_lock(app) | {"source": address}
    write(app / "plugin" / "skills.lock.json", json.dumps(lock).encode())

    assert sync_skills.main([], root=app) == 1
    assert "not allowed" in capsys.readouterr().err


def test_explains_a_computer_without_git(
    app: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The person reads one line, never a traceback."""
    monkeypatch.setenv("PATH", "")

    assert sync_skills.main([], root=app) == 1
    assert capsys.readouterr().err.startswith("Can't run git: ")


def test_explains_a_read_that_fails(tmp_path: Path) -> None:
    """Any git step that fails says which one it was."""
    with pytest.raises(sync_skills.SyncError, match=r"^git ls-tree failed: "):
        sync_skills.read_skill(tmp_path, "HEAD", "alpha")


def test_a_failed_write_keeps_the_old_copy(
    app: Path,
    source: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A full disk halfway through leaves the skill as it was, with no litter."""
    sync_skills.main(["--add", "alpha"], root=app)
    write(source / ".claude" / "skills" / "alpha" / "SKILL.md", b"newer")
    newer = commit(source)
    first = snapshot(app)
    write_bytes = Path.write_bytes

    def fill_the_disk(path: Path, content: bytes) -> int:
        if path.name == "run.sh":
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return write_bytes(path, content)

    monkeypatch.setattr(Path, "write_bytes", fill_the_disk)

    assert sync_skills.main(["--commit", newer], root=app) == 1
    assert os.strerror(errno.ENOSPC) in capsys.readouterr().err
    assert snapshot(app) == first


@pytest.mark.parametrize("bundled", [["alpha"], []])
def test_a_failed_swap_leaves_everything_as_it_was(
    app: Path, monkeypatch: pytest.MonkeyPatch, bundled: list[str]
) -> None:
    """The old copy has moved aside by then, so it has to come back."""
    if bundled:
        sync_skills.main(["--add", *bundled], root=app)
    first = snapshot(app)
    rename = Path.rename

    def refuse_the_new_one(path: Path, target: Path) -> Path:
        if path.name == "fresh":
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", refuse_the_new_one)

    assert sync_skills.main(["--add", "alpha"], root=app) == 1
    assert snapshot(app) == first


@pytest.mark.parametrize(
    "content, problem",
    [
        ("not json", "Can't read skills.lock.json"),
        ("[]", "Can't read skills.lock.json"),
        ("{}", "Can't read skills.lock.json"),
        (LOCK % (1, '"y"', "{}", "[]"), "needs a source"),
        (LOCK % ('"x"', '"y"', "[]", "[]"), "needs a list of skills"),
        (LOCK % ('"x"', '"y"', "{}", "{}"), "needs a list of skills"),
        (LOCK % ('"x"', '"y"', '{"../../a": {}}', "[]"), "'../../a'"),
        (LOCK % ('"x"', '"y"', "{}", "[]"), "'y' isn't a full commit"),
    ],
)
def test_explains_a_damaged_lock(
    app: Path, capsys: pytest.CaptureFixture[str], content: str, problem: str
) -> None:
    """A lock that can't be trusted stops the run, so it can't delete a folder."""
    write(app / "plugin" / "skills.lock.json", content.encode())
    first = snapshot(app)

    assert sync_skills.main([], root=app) == 1
    assert problem in capsys.readouterr().err
    assert snapshot(app) == first


def test_explains_a_missing_lock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a lock there's no commit to read."""
    assert sync_skills.main([], root=tmp_path) == 1
    assert "skills.lock.json" in capsys.readouterr().err


@pytest.fixture(name="alpha")
def make_bundle(app: Path) -> Path:
    """Bundle alpha, leave beta out, and return alpha's folder."""
    sync_skills.main(["--add", "alpha"], root=app)
    return app / "plugin" / "skills" / "alpha"


def test_the_plugin_here_matches_its_source(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """This is the check that stops a build when a copy drifts."""
    exit_code = check_skill_bundle.main()

    assert capsys.readouterr().err == ""
    assert exit_code == 0


def test_a_fresh_copy_passes(
    app: Path, alpha: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing is wrong right after a sync, even once Python left its cache."""
    write(alpha / "scripts" / "__pycache__" / "run.pyc", b"cache")

    assert check_skill_bundle.main(root=app) == 0
    assert capsys.readouterr().out == "Every copied skill matches its source (1).\n"


def test_one_changed_byte_fails_and_names_the_file(
    app: Path, alpha: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person learns which file it is and where to change it."""
    with (alpha / "SKILL.md").open("ab") as file:
        file.write(b"\n")

    assert check_skill_bundle.main(root=app) == 1
    assert capsys.readouterr().err == (
        "plugin/skills/alpha/SKILL.md differs from its source.\n"
        "Change a skill at its source, then run scripts/sync_skills.py.\n"
    )


def test_a_missing_file_and_an_extra_one_both_fail(
    app: Path, alpha: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A copy holds what the source holds, no less and no more."""
    (alpha / "scripts" / "run.sh").unlink()
    write(alpha / "scripts" / "new.sh", b"")

    assert check_skill_bundle.main(root=app) == 1
    problems = capsys.readouterr().err
    assert "plugin/skills/alpha/scripts/run.sh is missing." in problems
    assert "plugin/skills/alpha/scripts/new.sh isn't in the lock." in problems


def test_a_copy_that_the_lock_leaves_out_fails(
    app: Path, alpha: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A merge can keep the folder and lose its fingerprints."""
    write(alpha.parent / "beta" / "SKILL.md", b"Changed by hand.")

    assert check_skill_bundle.main(root=app) == 1
    assert capsys.readouterr().err.startswith(
        "plugin/skills/beta has the name of a skill at the source, and no "
        "fingerprints. If it's a copy, remove the folder and run "
        "scripts/sync_skills.py --add beta. If it's our own, rename it.\n"
    )


@pytest.mark.parametrize(
    "text, is_named",
    [
        ("Hand it to mutation-testing.", True),
        ("Try the mutation-testing-kit.", False),
        ("Fix error handling first.", False),
        ("Use the graph skill.", True),
        ("Ask `graph` about it.", True),
        ("Type /graph to start.", True),
        ("Not for this (use graph).", True),
        ("Draw a graph of the results.", False),
        ("Save it to docs/graph or graph/data.", False),
        ("See `paragraph` styles.", False),
    ],
)
def test_tells_a_skill_from_a_word(
    app: Path, capsys: pytest.CaptureFixture[str], text: str, is_named: bool
) -> None:
    """A plain word like "graph" counts only when it's written as a skill."""
    lock = read_lock(app) | {
        "left_out": ["error-handling", "graph", "mutation-testing"]
    }
    write(app / "plugin" / "skills.lock.json", json.dumps(lock).encode())
    write(app / "plugin" / "skills" / "own" / "SKILL.md", text.encode())

    assert check_skill_bundle.main(root=app) == is_named
    assert ("which isn't bundled" in capsys.readouterr().err) == is_named


def test_a_skill_nobody_has_fails_too(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A slip in one of the plugin's own skills is caught without a list."""
    page = app / "plugin" / "skills" / "own" / "references" / "more.md"
    write(page, b"Then use the `intervew` skill, not the `own` skill.")

    assert check_skill_bundle.main(root=app) == 1
    assert capsys.readouterr().err.startswith(
        "plugin/skills/own/references/more.md names the intervew skill, "
        "which isn't bundled.\n"
    )


def test_a_skill_on_its_way_may_be_named_until_it_arrives(
    app: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its place on the list ends when it's bundled, so the list only shrinks."""
    monkeypatch.setattr(check_skill_bundle, "ON_THE_WAY", {"some-skill": 1})
    skills = app / "plugin" / "skills"
    lock = read_lock(app) | {"left_out": ["some-skill"]}
    write(app / "plugin" / "skills.lock.json", json.dumps(lock).encode())
    write(skills / "own" / "SKILL.md", b"Then use some-skill.")
    assert check_skill_bundle.main(root=app) == 0

    write(skills / "some-skill" / "SKILL.md", b"Here now.")
    assert check_skill_bundle.main(root=app) == 1
    assert "some-skill is bundled now" in capsys.readouterr().err


@pytest.mark.parametrize(
    "text, absent",
    [
        ("Run `scripts/gone.py`.", "gone.py"),
        ('Run "${CLAUDE_SKILL_DIR}/scripts/gone.py".', "gone.py"),
        ('Run "${CLAUDE_PLUGIN_ROOT}/scripts/gone.py".', "gone.py"),
        ("Read [more](references/gone.md#part).", "gone.md"),
        ('Run `scripts/here.py` or "${CLAUDE_SKILL_DIR}/scripts/here.py".', ""),
        ('Run "${CLAUDE_PLUGIN_ROOT}/skills/own/scripts/here.py".', ""),
        ("Read [this](SKILL.md) and [that](https://example.com/scripts/x.py).", ""),
        ("In the person's app, run ./scripts/check-all.sh.", ""),
        ("Run `make`, read [`more`](gone.md) and run `make`.", "gone.md"),
        ("Fill it with `parts[kind](page)`.", ""),
    ],
)
def test_a_file_a_skill_points_to_must_be_shipped(
    app: Path, capsys: pytest.CaptureFixture[str], text: str, absent: str
) -> None:
    """A script or page that isn't there would stop the person halfway."""
    own = app / "plugin" / "skills" / "own"
    write(own / "SKILL.md", text.encode())
    write(own / "scripts" / "here.py", b"")

    assert check_skill_bundle.main(root=app) == bool(absent)
    assert (f"points to {absent}, which" in capsys.readouterr().err) == bool(absent)


def test_a_shared_page_points_only_to_what_is_shipped(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Several skills lead to it, so a slip there stops all of them."""
    line = check_skill_bundle.WHAT_IT_IS
    page = f'{line}\nRun "PLUGIN_FOLDER/scripts/gone.py", read [that](lost.md).'
    write(app / "plugin" / "references" / "shared.md", page.encode())

    assert check_skill_bundle.main(root=app) == 1
    found = capsys.readouterr().err
    assert "plugin/references/shared.md points to gone.py, which isn't" in found
    assert "plugin/references/shared.md points to lost.md, which isn't" in found


@pytest.mark.parametrize("name", ["CLAUDE_PLUGIN_ROOT", "CLAUDE_SKILL_DIR"])
@pytest.mark.parametrize(
    "where", ["references/shared.md", "skills/own/references/more.md"]
)
def test_a_folder_that_nobody_fills_in_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str], where: str, name: str
) -> None:
    """The shell would look for the script at the top of the disk."""
    write(app / "plugin" / where, f"Run ${{{name}}}/run.py.".encode())

    assert check_skill_bundle.main(root=app) == 1
    assert (
        f"plugin/{where} has ${{{name}}}, which is filled in only in a SKILL.md. "
        "Write PLUGIN_FOLDER, and say first what it stands for.\n"
    ) in capsys.readouterr().err


@pytest.mark.parametrize("order", [1, -1], ids=["before", "after"])
def test_a_page_says_what_the_folder_is_before_it_uses_it(
    app: Path, capsys: pytest.CaptureFixture[str], order: int
) -> None:
    """Whoever reads the first command has to know what to put there."""
    write(app / "plugin" / "scripts" / "run.py", b"")
    parts = [check_skill_bundle.WHAT_IT_IS, 'python3 "PLUGIN_FOLDER/scripts/run.py"']
    page = app / "plugin" / "references" / "shared.md"
    write(page, "\n".join(parts[::order]).encode())

    assert check_skill_bundle.main(root=app) == (order == -1)
    said = "shared.md uses PLUGIN_FOLDER before this line"
    assert (said in capsys.readouterr().err) == (order == -1)


def test_a_path_that_only_a_repo_has_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A plugin is installed outside the repo, so its skills aren't in there."""
    own = app / "plugin" / "skills" / "own"
    write(own / "SKILL.md", b"Run .claude/skills/own/scripts/here.py now.")
    write(own / "scripts" / "here.py", b"")

    assert check_skill_bundle.main(root=app) == 1
    assert capsys.readouterr().err.startswith(
        "plugin/skills/own/SKILL.md points to .claude/skills/own/scripts/here.py. "
        "An installed plugin isn't there.\n"
    )


@pytest.mark.parametrize(
    "line, command",
    [
        ("Then run `gh pr merge 12 --squash`.", "gh pr"),
        ("gh issue create --title x", "gh issue"),
        ("gh run view --job=5 --log", "gh run"),
        ("gh api graphql -f query=@q", "gh api graphql"),
        ("curl https://api.github.com/graphql", "api.github.com/graphql"),
        ("gh api repos/o/r/issues -f title=x", ""),
        ("Through pull requests, issues and a GraphQL schema of your own.", ""),
    ],
)
def test_a_command_that_duet_refuses_fails_and_names_the_line(
    app: Path, capsys: pytest.CaptureFixture[str], line: str, command: str
) -> None:
    """The skill would stop there, in the one place it's made for."""
    page = app / "plugin" / "skills" / "own" / "references" / "more.md"
    write(page, f"# More\n\n{line}\n".encode())

    assert check_skill_bundle.main(root=app) == bool(command)
    found = f"skills/own/references/more.md:3 has `{command}`, which Duet refuses."
    assert (found in capsys.readouterr().err) == bool(command)


def test_the_check_explains_a_missing_lock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a lock nothing can be compared, so the build stops."""
    assert check_skill_bundle.main(root=tmp_path) == 1
    assert "skills.lock.json" in capsys.readouterr().err
