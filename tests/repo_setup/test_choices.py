"""What gets built is what the page said when they agreed to it."""

from pathlib import Path

import pytest
import repo_setup
from goblin.setup.choices import (
    LANGUAGES,
    PAGE,
    Choices,
    SetupError,
    read_page,
    read_parts,
    save_page,
    write_page,
)

from tests.repo_setup.conftest import BOTH

CHOOSE = ["choose", "--repo", "o/salon", "--readers", "private"]


@pytest.mark.parametrize(
    "choices",
    [
        Choices("o/salon", "private", BOTH),
        Choices("o/my.app_2", "public", BOTH[::-1], "mit", "Ada O'Example, Inc."),
        Choices("o/salon", "public", (("python", "api"),), "apache-2.0"),
        *(Choices("o/salon", "private", ((name, ""),)) for name in LANGUAGES),
    ],
)
def test_the_page_gives_back_every_choice(app: Path, choices: Choices) -> None:
    """The starter is made from the page, so nothing may be lost on the way."""
    save_page(app, choices)

    assert read_page(app) == choices


def test_the_command_writes_the_page_and_says_to_wait(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The page alone allows nothing."""
    parts = ["--parts", "python:backend, typescript:frontend"]

    assert repo_setup.main([*CHOOSE, *parts, "--folder", str(app)]) == 0

    said = capsys.readouterr().out
    assert f"ask setup with --file {PAGE}" in said
    assert "wait for a yes" in said
    assert read_page(app) == Choices("o/salon", "private", BOTH)


@pytest.mark.parametrize(
    "words",
    [
        "| Repo | o/salon |",
        "| Starter | Python in `backend/`, TypeScript in `frontend/` |",
        "| License | None yet, so nobody else may use it |",
        "goes straight onto the main branch. No review looks at them",
        "no file you already have in the repo is replaced",
    ],
)
def test_the_page_says_what_the_yes_allows(words: str) -> None:
    """Pushing to the main branch skips the review, so it can't be left out."""
    page = write_page(Choices("o/salon", "private", BOTH))

    assert words.replace("goes", "go") in page


@pytest.mark.parametrize(
    ("readers", "lock"),
    [("public", "The main branch gets a lock."), ("private", "can't lock its main")],
)
def test_the_page_promises_only_the_lock_they_will_get(readers: str, lock: str) -> None:
    """A free private repo has none, and that's known before the yes."""
    assert lock in write_page(Choices("o/salon", readers, BOTH))


@pytest.mark.parametrize(
    "change",
    [
        ("o/salon", "o/another"),
        ("None yet, so nobody else may use it", "Whatever you like"),
        ("Only you", "Everyone"),
        ("`frontend/`", "`../up/`"),
        ("| Repo |", "| Place |"),
        ("press **Merge**", "do nothing"),
    ],
)
def test_a_page_changed_by_hand_counts_for_nothing(
    app: Path, change: tuple[str, str]
) -> None:
    """Even one that still reads well, like a wish for less review."""
    page = save_page(app, Choices("o/salon", "private", BOTH))
    page.write_text(page.read_text(encoding="utf-8").replace(*change), encoding="utf-8")

    if change[0] == "o/salon":
        # The name is on the page twice, and a full swap is a page of its own. The
        # yes covers the exact bytes, so it doesn't reach that page.
        page.write_text(
            page.read_text(encoding="utf-8").replace("# Setting up another", "# Hi"),
            encoding="utf-8",
        )
    with pytest.raises(SetupError, match="isn't as the script wrote it"):
        read_page(app)


def test_there_is_no_page_yet(app: Path) -> None:
    """The message names the command that makes one."""
    with pytest.raises(SetupError, match=r"repo_setup\.py choose"):
        read_page(app)


def test_an_app_without_a_plan_gets_no_page(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Repo setup comes after the plan."""
    command = [*CHOOSE, "--parts", "python", "--folder", str(tmp_path)]

    assert repo_setup.main(command) == 1
    assert "There's no docs/goblin" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("parts", "problem"),
    [
        ("cobol", "Choose from these languages: python,"),
        ("", "Choose from these languages"),
        ("python,typescript", "with a folder each"),
        ("go:server", "with a folder each"),
        ("python:Back end", "with a folder each"),
        ("python:../up", "with a folder each"),
        ("python:app,typescript:app", "each folder once"),
        ("python:a,python:b", "Name each language"),
    ],
)
def test_parts_that_the_starter_cannot_be_made_from(parts: str, problem: str) -> None:
    """They hear it before they agree to a page with it on."""
    with pytest.raises(SetupError, match=problem):
        Choices("o/salon", "private", read_parts(parts))


@pytest.mark.parametrize(
    ("chosen", "holder"),
    [("mit", ""), ("none", "Ada"), ("mit", "Ada | Bo"), ("mit", "a\nb"), ("gpl", "")],
)
def test_a_license_needs_exactly_what_it_prints(chosen: str, holder: str) -> None:
    """MIT names somebody. A mark could break out of the table on the page."""
    with pytest.raises(SetupError):
        Choices("o/salon", "private", BOTH, chosen, holder)
