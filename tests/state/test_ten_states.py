"""Ten apps in ten states, and a session that remembers nothing.

Five wait in a folder. They're recorded in tests/situations/start, where the
runner replays them against the skill too. Five are on GitHub, which a replay
can't reach, so they're made up here.
"""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
import where_was_i

from tests.github.fake import Answer, FakeGitHub
from tests.state.apps import (
    SCOPED,
    ask,
    fill,
    put_checks_on_github,
    put_file_on_github,
    put_issues_on_github,
    put_on_github,
    put_pulls_on_github,
)

RECORDED = Path(__file__).parents[1] / "situations" / "start"
IN_A_FOLDER = {
    "a-new-app": "Idea",
    "an-idea-and-no-interview": "Interview",
    "decided-and-no-spec": "Spec",
    "scoped-and-no-repo": "Repo",
    "half-built": "Rescue",
}
DONE = {"state": "closed"}
LAUNCHED = SCOPED | {"DESIGN.md": "x", "LAUNCH.md": "x"}


def red_with_a_pull_request(fake: FakeGitHub) -> None:
    """Main broke while a pull request was open."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [{"state": "open"}])
    put_pulls_on_github(fake, [{"number": 7}])
    put_checks_on_github(fake, "failure")


def between_two_issues(fake: FakeGitHub) -> None:
    """One issue of the epic is merged, and the next isn't started."""
    put_on_github(fake, SCOPED)
    epic = {"state": "open", "body": "- [x] #2\n- [ ] #3"}
    put_issues_on_github(fake, [epic, DONE, {"state": "open"}])


def built_with_old_notes(fake: FakeGitHub) -> None:
    """Every issue is closed, and the state file still says Build."""
    put_on_github(fake, SCOPED)
    put_issues_on_github(fake, [DONE])
    put_file_on_github(fake, "state.json", '{"step": "Build"}')


def in_use(fake: FakeGitHub) -> None:
    """The app was launched, and nothing is open."""
    put_on_github(fake, LAUNCHED)
    put_issues_on_github(fake, [DONE])


@pytest.mark.parametrize(("name", "step"), IN_A_FOLDER.items(), ids=str)
def test_a_folder_names_its_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, step: str
) -> None:
    """The recorded folder is all that the session has."""
    recording = json.loads((RECORDED / f"{name}.json").read_text(encoding="utf-8"))
    for path, text in recording["files"].items():
        fill((tmp_path / path).parent, {Path(path).name: text})

    answer = ask(capsys, "--folder", str(tmp_path))

    assert answer["step"] == step
    assert answer["why"]
    assert answer["next"]


@pytest.mark.parametrize(
    ("make", "step", "where"),
    [
        (red_with_a_pull_request, "Red main branch", f"/commit/{'ab' * 20}"),
        (between_two_issues, "Build", "/issues/3"),
        (built_with_old_notes, "Look", None),
        (in_use, "Use", None),
    ],
)
def test_a_repo_names_its_step(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    make: Callable[[FakeGitHub], None],
    step: str,
    where: str | None,
) -> None:
    """GitHub is all that the session has."""
    make(fake)

    answer = ask(capsys, "--repo", "o/r", api=fake.url)

    assert answer["step"] == step
    assert answer["where"] == (where and f"https://github.com/o/r{where}")


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_repo_out_of_reach_is_never_a_new_app(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    """The tenth state: the app is there, and this session can't see it."""
    fake.on("GET", "/repos/o/r", Answer(status, {"message": "No."}))

    assert where_was_i.main(["--repo", "o/r"], api=fake.url) == 3

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Can't reach o/r: ")
