"""`where_was_i.py` names the step from the planning files that are there."""

import json
import subprocess  # nosec B404 - runs this repo's own script
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import where_was_i
from goblin.state.look import WAITING

from tests.github.fake import Answer, FakeGitHub
from tests.state.apps import (
    DECIDED,
    FOLDER,
    IDEA,
    INTERVIEWED,
    SCOPED,
    TOP,
    TREE,
    ask,
    fill,
    put_issues_on_github,
    put_merged_on_github,
    put_on_github,
    put_pulls_on_github,
    refuse,
)

SCRIPT = Path(__file__).parents[2] / "plugin" / "scripts" / "where_was_i.py"
# The planning files that are there, and the step they lead to.
STEPS = [
    pytest.param({}, 1, "Idea", id="nothing"),
    pytest.param({"SPEC.md": "x"}, 1, "Idea", id="a spec with no idea"),
    pytest.param({"IDEA.md": ""}, 1, "Idea", id="an empty idea"),
    pytest.param({"IDEA.md": IDEA}, 2, "Interview", id="an idea"),
    pytest.param({"IDEA.md": INTERVIEWED}, 3, "Decide", id="an interview"),
    pytest.param(DECIDED, 4, "Spec", id="decisions"),
    pytest.param(DECIDED | {"IDEA.md": IDEA}, 4, "Spec", id="no interview kept"),
    pytest.param(DECIDED | {"SPEC.md": "x"}, 5, "Scope", id="a spec"),
]
# Files in an app that no goblin planned, and whether they give it away.
UNPLANNED = [
    pytest.param(["package.json"], "Rescue", id="a list of packages"),
    pytest.param(["server.py"], "Rescue", id="code at the top"),
    pytest.param(["web/App.tsx"], "Rescue", id="code one folder down"),
    pytest.param(["index.html", "SPEC.md"], "Rescue", id="a site and its own spec"),
    pytest.param(["README.md", "docs/plan.html"], "Idea", id="only words"),
    pytest.param([".tools/run.py", ".hidden.py"], "Idea", id="hidden files"),
    pytest.param(["notes/old/try.py"], "Idea", id="code far down"),
    pytest.param(["app.py", "docs/goblin/IDEA.md"], "Interview", id="an idea"),
    pytest.param(["app.py", "docs/goblin/DECISIONS.md"], "Idea", id="decisions"),
]

# An epic, and the one issue in it.
FILED: list[dict[str, Any]] = [
    {"state": "open", "body": "- [ ] #2", "labels": [{"name": "epic"}]},
    {"state": "open", "body": ""},
]


@pytest.mark.parametrize("files, number, step", STEPS)
def test_a_folder_leads_to_its_step(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    files: dict[str, str],
    number: int,
    step: str,
) -> None:
    """The first planning file that's missing names the step."""
    answer = ask(capsys, "--folder", str(fill(tmp_path, files)))

    assert (answer["number"], answer["step"]) == (number, step)


@pytest.mark.parametrize("place", ["folder", "repo"])
def test_answers_that_wait_for_a_yes_are_played_back(
    tmp_path: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str], place: str
) -> None:
    """A new session would ask the same questions again."""
    files = {"IDEA.md": f"{IDEA}\n{WAITING}\r\n\n- **A1. Who:** Everyone.\n"}
    if place == "folder":
        answer = ask(capsys, "--folder", str(fill(tmp_path, files)))
    else:
        put_on_github(fake, files)
        answer = ask(capsys, "--repo", "o/r", api=fake.url)

    assert (answer["step"], answer["skill"]) == ("Interview", "interview")
    assert answer["why"] == "The answers in IDEA.md wait for a yes."
    assert "Play them back" in answer["next"]


@pytest.mark.parametrize("files, number, step", STEPS)
def test_a_repo_leads_to_the_same_step(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    files: dict[str, str],
    number: int,
    step: str,
) -> None:
    """The same files on GitHub give the same answer."""
    put_on_github(fake, files)

    answer = ask(capsys, "--repo", "o/r", api=fake.url)

    assert (answer["number"], answer["step"]) == (number, step)


def test_the_answer_says_why_and_what_comes_next(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A session that remembers nothing can carry on from it."""
    assert ask(capsys, "--folder", str(fill(tmp_path, DECIDED))) == {
        "number": 4,
        "step": "Spec",
        "why": "There's no SPEC.md yet.",
        "next": "Write the full, wide spec.",
        "skill": where_was_i.skill_here("write-spec"),
        "where": None,
        "note": None,
        "sensitive": None,
    }


@pytest.mark.parametrize("paths, step", UNPLANNED)
def test_a_half_built_app_goes_to_the_rescue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], paths: list[str], step: str
) -> None:
    """Code with no goblin's plan beside it has a start of its own."""
    for path in paths:
        fill((tmp_path / path).parent, {Path(path).name: "x"})

    answer = ask(capsys, "--folder", str(tmp_path))

    assert answer["step"] == step
    assert (answer["number"] is None) == (step == "Rescue")


@pytest.mark.parametrize("paths, step", UNPLANNED)
def test_a_half_built_app_on_github_goes_there_too(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], paths: list[str], step: str
) -> None:
    """The same files on GitHub give the same answer."""
    planned = [path for path in paths if path.startswith("docs/goblin/")]
    put_on_github(fake, {Path(path).name: "x" for path in planned})
    tree = [{"path": path, "type": "blob", "sha": "ab"} for path in paths]
    folder = {"path": "a-module.py", "type": "commit"}
    fake.on("GET", TREE, Answer(body={"tree": [*tree, folder], "truncated": True}))

    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == step


def test_a_list_cut_short_does_not_hide_the_app(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """In a huge repo, GitHub can stop before it gets to the code at the top."""
    put_on_github(fake, {})
    top = [{"path": "zoo.py", "type": "blob", "sha": "ab"}]
    cut = [{"path": "assets/a.png", "type": "blob", "sha": "ab"}]
    fake.on("GET", TOP, Answer(body={"tree": top}))
    fake.on("GET", TREE, Answer(body={"tree": cut, "truncated": True}))

    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == "Rescue"


def test_hidden_folders_are_never_opened(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A repo's own .git can hold thousands of files."""
    fill(tmp_path / ".git", {"run.py": "x"})
    fill(tmp_path / "notes", {"plan.md": "x"})
    opened = []
    list_folder = Path.iterdir

    def listen(folder: Path) -> Iterator[Path]:
        opened.append(folder.name)
        return list_folder(folder)

    monkeypatch.setattr(Path, "iterdir", listen)

    assert ask(capsys, "--folder", str(tmp_path))["step"] == "Idea"
    assert "notes" in opened
    assert ".git" not in opened


def test_a_skill_is_named_only_when_the_plugin_has_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Skills arrive one at a time, and a missing one can't be used."""
    fill(tmp_path, {"IDEA.md": INTERVIEWED})

    assert ask(capsys, "--folder", str(tmp_path))["skill"] == "decide"
    assert where_was_i.skill_here("decide", skills=tmp_path) is None


def test_files_in_docs_goblin_win_over_loose_ones(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A SPEC.md at the top of somebody's app isn't the goblin's."""
    fill(tmp_path, SCOPED)
    fill(tmp_path / "docs" / "goblin", {"IDEA.md": IDEA})

    assert ask(capsys, "--folder", str(tmp_path))["step"] == "Interview"


def test_a_folder_with_the_wrong_kind_of_name_does_not_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder called IDEA.md holds no idea."""
    (tmp_path / "IDEA.md").mkdir()

    assert ask(capsys, "--folder", str(tmp_path))["step"] == "Idea"


def test_after_the_scope_comes_the_repo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Planning is finished, and there's nowhere to build yet."""
    answer = ask(capsys, "--folder", str(fill(tmp_path, SCOPED)))

    assert (answer["number"], answer["step"]) == (6, "Repo")


def test_a_clone_sends_you_to_the_issues(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Files can't show whether issues are filed, and the answer admits it."""
    (tmp_path / ".git").mkdir()

    answer = ask(capsys, "--folder", str(fill(tmp_path, SCOPED)))

    assert (answer["number"], answer["step"]) == (7, "Epic")
    assert "Files can't show" in answer["why"]
    assert "issues on GitHub" in answer["next"]


@pytest.mark.parametrize(
    "heading, step",
    [
        ("## The interview", "Decide"),
        ("## First interview answers  ", "Decide"),
        ("## INTERVIEW\r", "Decide"),
        ("## Job interview", "Interview"),
        ("## Interview scheduling", "Interview"),
        ("### Interview answers", "Interview"),
        ("I had an interview", "Interview"),
        ("Not a heading ## Interview", "Interview"),
    ],
)
def test_only_the_interview_section_counts_as_answers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], heading: str, step: str
) -> None:
    """An app about interviews still gets its own interview."""
    idea = f"# Idea\n\n{heading}\n\n- Text\n".encode() + b"\xff"
    (tmp_path / "IDEA.md").write_bytes(idea)

    assert ask(capsys, "--folder", str(tmp_path))["step"] == step


def test_a_missing_folder_is_not_a_new_app(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong path is a mistake to report."""
    missing = tmp_path / "missing"

    assert where_was_i.main(["--folder", str(missing)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"Can't read {missing}: No such file or directory.\n"


def test_an_empty_repo_is_a_new_app(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """A repo made a minute ago holds no idea yet."""
    put_on_github(fake, {})
    empty = Answer(409, {"message": "Git Repository is empty."})
    fake.on("GET", "/repos/o/r/commits?per_page=1", empty)

    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == "Idea"


def test_a_repo_with_no_planning_folder_has_no_files(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the folder is missing, because the repo itself was reached."""
    put_on_github(fake, {})
    fake.on("GET", FOLDER, Answer(404, {"message": "Not Found"}))

    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == "Idea"


def test_folders_and_other_files_on_github_do_not_count(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only a file with the right name and something in it is a planning file."""
    put_on_github(fake, {})
    listed = [
        {"name": "IDEA.md", "type": "dir", "size": 1},
        {"name": "NOTES.md", "type": "file", "size": 1},
        "odd",
    ]
    fake.on("GET", FOLDER, Answer(body=listed))

    assert ask(capsys, "--repo", "o/r", api=fake.url)["step"] == "Idea"


def test_a_repo_out_of_reach_is_not_a_new_app(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """No access gets its own exit code and no step."""
    assert where_was_i.main(["--repo", "o/r"], api=fake.url) == 3

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Can't reach o/r: ")


@pytest.mark.parametrize(
    "path, answer, problem",
    [
        (FOLDER, Answer(502, {"message": "Bad gateway"}), "502: Bad gateway"),
        (FOLDER, Answer(body={"type": "file"}), "docs/goblin isn't a folder"),
        (f"{FOLDER}/IDEA.md", Answer(body={}), "can't read IDEA.md in it"),
        (f"{FOLDER}/IDEA.md", Answer(body=[]), "can't read IDEA.md in it"),
        (f"{FOLDER}/IDEA.md", Answer(body={"content": "a"}), "can't read IDEA.md"),
        (f"{FOLDER}/IDEA.md", Answer(body={"content": ""}), "too big to read"),
        (TREE, Answer(body={}), "can't read the list of files"),
        (TREE, Answer(body={"tree": None}), "can't read the list of files"),
    ],
)
def test_trouble_at_github_is_not_a_new_app(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    path: str,
    answer: Answer,
    problem: str,
) -> None:
    """A half-broken answer never turns into a step."""
    put_on_github(fake, {} if path == TREE else {"IDEA.md": IDEA})
    fake.on("GET", path, answer)

    assert problem in refuse(capsys, fake)


def test_no_key_is_explained_before_github_is_asked(
    fake: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A folder needs no key, and a repo does."""
    monkeypatch.delenv("GH_TOKEN")

    assert where_was_i.main(["--repo", "o/r"], api=fake.url) == 1
    assert capsys.readouterr().err == "No GitHub key. Set GH_TOKEN first.\n"
    assert not fake.received


@pytest.mark.parametrize(
    "places, step",
    [
        ({"repo": {}, "folder": SCOPED}, "Repo"),
        ({"repo": {"IDEA.md": IDEA}, "folder": SCOPED}, "Interview"),
        ({"repo": {}, "folder": {}}, "Idea"),
    ],
)
def test_a_folder_counts_until_the_repo_holds_the_plan(
    tmp_path: Path,
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    places: dict[str, dict[str, str]],
    step: str,
) -> None:
    """A repo made early doesn't hide the files that wait for it."""
    put_on_github(fake, places["repo"])
    folder = str(fill(tmp_path, places["folder"]))

    answer = ask(capsys, "--repo", "o/r", "--folder", folder, api=fake.url)

    assert answer["step"] == step


@pytest.mark.parametrize("code_in", ["repo", "folder"])
def test_code_in_either_place_goes_to_the_rescue(
    tmp_path: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str], code_in: str
) -> None:
    """An empty place never hides the app in the other one."""
    put_on_github(fake, {})
    if code_in == "repo":
        tree = [{"path": "app.py", "type": "blob", "sha": "ab"}]
        fake.on("GET", TREE, Answer(body={"tree": tree}))
    else:
        fill(tmp_path, {"app.py": "x"})

    answer = ask(capsys, "--repo", "o/r", "--folder", str(tmp_path), api=fake.url)

    assert answer["step"] == "Rescue"


@pytest.fixture(name="apart")
def make_plan_apart(tmp_path: Path, fake: FakeGitHub) -> list[str]:
    """Put code in a repo and its scoped plan in a folder, and name both."""
    put_on_github(fake, {})
    tree = [{"path": "app.py", "type": "blob", "sha": "ab"}]
    fake.on("GET", TREE, Answer(body={"tree": tree}))
    put_merged_on_github(fake, "OWNER")
    return ["--repo", "o/r", "--folder", str(fill(tmp_path, SCOPED))]


@pytest.mark.parametrize("writers", [[], ["NONE"]])
def test_a_scaffold_does_not_hide_the_plan_that_still_waits(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    apart: list[str],
    writers: list[str],
) -> None:
    """Repo setup stopped halfway: the code is in, and the plan isn't yet."""
    put_merged_on_github(fake, *writers)

    assert ask(capsys, *apart, api=fake.url)["step"] == "Repo"


@pytest.mark.parametrize("stray", [None, "open", "closed"])
def test_building_without_the_plan_leads_back_to_the_epic(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    apart: list[str],
    stray: str | None,
) -> None:
    """An app was built this way once. It had an issue for a font, and no epic."""
    if stray:
        put_issues_on_github(fake, [{"state": stray, "title": "Ship the fonts"}])

    answer = ask(capsys, *apart, api=fake.url)

    assert (answer["step"], answer["skill"]) == ("Epic", "file-epic")
    assert "no issue is filed" in answer["why"]
    assert answer["next"].startswith("Write no more code yet.")
    assert answer["note"] is None


def test_a_plan_that_is_not_scoped_yet_is_not_ready_for_issues(
    tmp_path: Path,
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    apart: list[str],
) -> None:
    """Code that got ahead of the plan doesn't skip a step of it."""
    (tmp_path / "SCOPE.md").unlink()

    assert ask(capsys, *apart, api=fake.url)["step"] == "Scope"


def test_an_issue_of_a_plan_kept_apart_is_built_without_the_lane(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], apart: list[str]
) -> None:
    """The lane reads the plan on the main branch, and would refuse each one."""
    put_issues_on_github(fake, FILED)

    answer = ask(capsys, *apart, api=fake.url)

    assert (answer["step"], answer["skill"]) == ("Build", "drain")
    assert answer["where"] == "https://github.com/o/r/issues/2"


@pytest.mark.parametrize("filed", [False, True])
def test_open_work_does_not_hide_that_nothing_is_filed(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    apart: list[str],
    filed: bool,
) -> None:
    """The pull request comes first, and the next one would hide it again."""
    put_pulls_on_github(fake, [{"number": 7}])
    if filed:
        put_issues_on_github(fake, FILED)

    answer = ask(capsys, *apart, api=fake.url)

    assert answer["step"] == "Open pull request"
    assert answer["note"] == (None if filed else where_was_i.NOT_FILED)


@pytest.mark.parametrize("arguments", [[], ["--repo", "../r"]])
def test_it_needs_a_place_to_look(arguments: list[str]) -> None:
    """A wrong command gets no step."""
    with pytest.raises(SystemExit) as caught:
        where_was_i.main(arguments)

    assert caught.value.code == 2


def test_the_script_runs_from_any_folder(tmp_path: Path) -> None:
    """Skills run it from the person's project, not from the plugin."""
    result = subprocess.run(  # nosec B603 - fixed command, no outside input
        [sys.executable, str(SCRIPT), "--folder", "."],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )

    assert json.loads(result.stdout)["step"] == "Idea"
