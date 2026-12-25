"""The starter goes into an empty repo, after both yeses, and replaces nothing."""

import os
import re
import stat
import subprocess
import sys
import venv
from pathlib import Path

import pytest
import repo_setup
from goblin.setup.choices import Choices, SetupError, save_page
from goblin.setup.starter import (
    GENERATOR,
    Written,
    Yeses,
    add_starter,
    init_options,
    make_starter,
    run,
    without_keys,
)

from tests.repo_setup.conftest import BOTH, SCOPE_YES, SETUP_YES

YESES = Yeses(SCOPE_YES, SETUP_YES)
REVIEWER = ".github/workflows/code-review.yml"
MADE = {
    ".secrets.baseline": b"Made now\n",
    ".gitignore": b"node_modules/\n",
    REVIEWER: b"name: Code Review\n",
    ".github/workflows/ci.yml": b"name: Quality Checks\n",
    "README.md": b"# salon\n",
    "scripts/check-all.sh": b"#!/usr/bin/env bash\ntrue\n",
}


@pytest.fixture(name="clone")
def make_clone(tmp_path: Path) -> Path:
    """Make a clone of a repo with nothing in it."""
    clone = tmp_path / "clone"
    (clone / ".git").mkdir(parents=True)
    (clone / ".git/HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    return clone


def make(_choices: Choices) -> dict[str, bytes]:
    """Stand in for the generator."""
    return MADE.copy()


def refuse(choices: Choices) -> dict[str, bytes]:
    """Fail the test, because the generator shouldn't have been started."""
    raise AssertionError(choices)


def everything(folder: Path) -> dict[str, bytes]:
    """Return what a folder holds, to see that nothing changed."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_an_empty_repo_gets_the_starter_without_its_reviewer(
    agreed: Path, clone: Path
) -> None:
    """App Goblin's own reviewer comes in the first pull request."""
    written = add_starter(agreed, clone, YESES, make)

    assert written == Written(sorted({*MADE} - {REVIEWER}), [])
    assert not (clone / REVIEWER).exists()
    assert (clone / "README.md").read_bytes() == MADE["README.md"]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such right")
def test_only_scripts_may_run(agreed: Path, clone: Path) -> None:
    """The checks can't start without it."""
    add_starter(agreed, clone, YESES, make)

    assert (clone / "scripts/check-all.sh").stat().st_mode & stat.S_IXUSR
    assert not (clone / "README.md").stat().st_mode & stat.S_IXUSR


def test_what_github_put_in_a_new_repo_stays(agreed: Path, clone: Path) -> None:
    """A license they picked there is theirs, and so is the planning folder."""
    (clone / "README.md").write_text("Mine\n", encoding="utf-8")
    (clone / "LICENSE").write_text("Mine\n", encoding="utf-8")
    (clone / "docs/goblin").mkdir(parents=True)
    (clone / "docs/goblin/IDEA.md").write_text("Mine\n", encoding="utf-8")

    written = add_starter(agreed, clone, YESES, make)

    assert written.kept == ["LICENSE", "README.md"]
    assert "README.md" not in written.new
    for name in ("LICENSE", "README.md", "docs/goblin/IDEA.md"):
        assert (clone / name).read_text(encoding="utf-8") == "Mine\n"


def test_stopping_halfway_and_starting_again_adds_the_rest(
    agreed: Path, clone: Path
) -> None:
    """Some files arrived before the chat ended."""
    add_starter(agreed, clone, YESES, make)
    (clone / ".gitignore").unlink()
    (clone / ".secrets.baseline").write_text("Made a minute ago\n", encoding="utf-8")

    assert add_starter(agreed, clone, YESES, make) == Written([".gitignore"], [])
    assert add_starter(agreed, clone, YESES, make) == Written([], [])


@pytest.mark.parametrize("name", ["index.html", "scripts/check-all.sh", "src/a/b.py"])
def test_a_repo_with_an_app_in_it_is_left_alone(
    agreed: Path, clone: Path, name: str
) -> None:
    """That's a rescue. A file of the same name could be theirs too."""
    path = clone / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("Theirs\n", encoding="utf-8")
    before = everything(clone)

    with pytest.raises(SetupError, match=f"already holds {name}.*rescue-audit"):
        add_starter(agreed, clone, YESES, make)

    assert everything(clone) == before


def test_a_long_list_of_files_is_cut_short(agreed: Path, clone: Path) -> None:
    """Nobody reads forty names."""
    for number in range(5):
        (clone / f"{number}.py").touch()

    with pytest.raises(SetupError, match=r"holds 0\.py, 1\.py, 2\.py and 2 more\."):
        add_starter(agreed, clone, YESES, make)


@pytest.mark.skipif(sys.platform == "win32", reason="links need a right there")
def test_nothing_is_written_through_a_link(
    agreed: Path, clone: Path, tmp_path: Path
) -> None:
    """A link in the repo could lead anywhere on this computer."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (clone / "scripts").symlink_to(outside)

    with pytest.raises(SetupError, match="already holds scripts"):
        add_starter(agreed, clone, YESES, make)

    assert not list(outside.iterdir())


@pytest.mark.parametrize(
    ("yeses", "problem"),
    [
        (Yeses(None, SETUP_YES), "nothing gets built yet"),
        (Yeses("msg_9", SETUP_YES), "nothing gets built yet"),
        (Yeses(SCOPE_YES, None), "The record points to message msg_2"),
        (Yeses(SCOPE_YES, SCOPE_YES), "points to another message"),
    ],
)
def test_without_both_yeses_nothing_starts(
    agreed: Path, clone: Path, yeses: Yeses, problem: str
) -> None:
    """The generator isn't even fetched."""
    with pytest.raises(SetupError, match=problem):
        add_starter(agreed, clone, yeses, refuse)


def test_a_page_written_after_the_yes_needs_another(agreed: Path, clone: Path) -> None:
    """They agreed to a private repo, and this one is public."""
    save_page(agreed, Choices("o/salon", "public", BOTH))

    with pytest.raises(SetupError, match=r"SETUP\.md changed after the setup yes"):
        add_starter(agreed, clone, YESES, refuse)


def test_a_folder_that_is_no_clone_is_refused(agreed: Path, tmp_path: Path) -> None:
    """Files there would never reach GitHub."""
    with pytest.raises(SetupError, match="isn't a clone of a repo"):
        add_starter(agreed, tmp_path, YESES, refuse)


def test_the_command_says_what_it_added_and_what_comes_next(
    agreed: Path,
    clone: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The second time, there's nothing to add."""
    monkeypatch.setattr(repo_setup, "make_starter", make)
    (clone / "README.md").write_text("Mine\n", encoding="utf-8")
    command = ["starter", "--folder", str(agreed), "--to", str(clone)]
    command += ["--scope-yes", SCOPE_YES, "--setup-yes", SETUP_YES]

    assert repo_setup.main(command) == 0
    said = capsys.readouterr().out
    assert said.startswith(f"Added 4 files to {clone}.\nKept theirs as they are: ")

    assert repo_setup.main(command) == 0
    assert capsys.readouterr().out.startswith("The starter is already there.")


def test_the_generator_is_told_what_the_page_says() -> None:
    """A repo's name may have dots, and an app's name there may not."""
    choices = Choices("o/my.salon", "public", BOTH, "mit", "Ada Example")

    assert init_options(choices, Path("made")) == [
        *("init", "--project-name", "my-salon"),
        *("--language", "python:backend", "--language", "typescript:frontend"),
        *("--license", "mit", "--copyright-holder", "Ada Example"),
        *("--output-dir", "made", "--offline", "--no-interactive"),
    ]
    alone = init_options(Choices("o/a", "private", (("go", ""),)), Path("made"))
    assert alone[3:5] == ["--language", "go"]
    assert "--copyright-holder" not in alone


def test_the_generator_is_one_exact_version() -> None:
    """A name or a branch could mean something else tomorrow."""
    place = "https://github.com/Geoffe-Ga/start_green_stay_green/archive/"

    assert re.fullmatch(
        rf"start-green-stay-green @ {re.escape(place)}[0-9a-f]{{40}}\.tar\.gz",
        GENERATOR,
    )


def test_the_starter_is_made_away_from_the_repo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """It's installed for this one time, and only its files come back."""
    commands: list[list[str]] = []

    def pretend(command: list[str], minutes: int) -> None:
        commands.append(command)
        assert minutes > 0
        if "init" in command:
            made = Path(command[command.index("--output-dir") + 1], "salon", "src")
            made.mkdir(parents=True)
            (made / "a.py").write_bytes(b"1\n")

    monkeypatch.setattr(venv, "create", lambda *_args, **_named: None)

    files = make_starter(Choices("o/salon", "private", BOTH), pretend)

    assert files == {"src/a.py": b"1\n"}
    assert [command[-1] for command in commands] == [GENERATOR, "--no-interactive"]
    assert not Path(commands[0][0]).exists()


def test_a_command_that_fails_passes_on_its_last_words() -> None:
    """The person hears a reason, and not forty lines."""
    script = "import sys; print('first', file=sys.stderr); sys.exit('no such version')"

    with pytest.raises(SetupError, match=r"It said: no such version$"):
        run([sys.executable, "-c", script], 1)
    with pytest.raises(SetupError, match=r"It said: no reason given$"):
        run([sys.executable, "-c", "raise SystemExit(3)"], 1)


def test_a_command_that_hangs_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    """A download can stall for good."""

    def hang(*_command: object, **named: float) -> None:
        raise subprocess.TimeoutExpired("pip", named["timeout"])

    monkeypatch.setattr(subprocess, "run", hang)

    with pytest.raises(SetupError, match="nothing for 5 minutes"):
        run(["pip"], 5)


def test_a_downloaded_program_never_sees_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """It has no use for one, and it runs code from other people."""
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    script = "import os, sys; sys.exit('GH_TOKEN' in os.environ)"

    run([sys.executable, "-c", script], 1)

    kept = {"PATH": "/bin", "HTTPS_PROXY": "http://localhost"}
    secret = {"API_KEY": "1", "db_password": "1", "MY_SECRET": "1", "Gh_Token": "1"}
    git = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "a", "GIT_CONFIG_VALUE_0": "b"}
    assert without_keys(kept | secret | git) == kept
    assert "GH_TOKEN" in os.environ
