"""`where_was_i.py` names the step from the planning files that are there."""

import base64
import json
import subprocess  # nosec B404 - runs this repo's own script
import sys
from pathlib import Path
from typing import Any

import pytest
import where_was_i

from tests.github.fake import Answer, FakeGitHub

SCRIPT = Path(__file__).parents[2] / "plugin" / "scripts" / "where_was_i.py"
IDEA = "# The idea\n\nA booking page for my salon.\n"
INTERVIEWED = IDEA + "\n## Interview answers\n\n- One location.\n"
DECIDED = {"IDEA.md": INTERVIEWED, "DECISIONS.md": "x"}
SCOPED = DECIDED | {"SPEC.md": "x", "SCOPE.md": "x"}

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
FOLDER = "/repos/o/r/contents/docs/goblin"


def fill(folder: Path, files: dict[str, str]) -> Path:
    """Write planning files into a folder."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def put_on_github(fake: FakeGitHub, files: dict[str, str]) -> None:
    """Pretend that a repo holds these planning files."""
    repo = {"full_name": "o/r", "default_branch": "main", "private": True}
    fake.on("GET", "/repos/o/r", Answer(body=repo))
    fake.on("GET", "/repos/o/r/commits?per_page=1", Answer(body=[{"sha": "ab"}]))
    listed = [
        {"name": name, "type": "file", "size": len(text)}
        for name, text in files.items()
    ]
    fake.on("GET", FOLDER, Answer(body=listed))
    # GitHub breaks long text into lines, as this does.
    content = base64.encodebytes(files.get("IDEA.md", "").encode()).decode()
    fake.on("GET", f"{FOLDER}/IDEA.md", Answer(body={"content": content}))


def ask(
    capsys: pytest.CaptureFixture[str], *arguments: str, api: str = ""
) -> dict[str, Any]:
    """Run the script and return its answer."""
    assert where_was_i.main(list(arguments), api=api) == 0
    answer: dict[str, Any] = json.loads(capsys.readouterr().out)
    return answer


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
    }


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


def test_after_the_repo_it_sends_you_to_the_issues(
    tmp_path: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Files can't show whether issues are filed, and the answer admits it."""
    (tmp_path / ".git").mkdir()
    put_on_github(fake, SCOPED)

    here = ask(capsys, "--folder", str(fill(tmp_path, SCOPED)))
    there = ask(capsys, "--repo", "o/r", api=fake.url)

    assert here == there
    assert (here["number"], here["step"]) == (7, "Epic")
    assert "Files can't show" in here["why"]
    assert "issues on GitHub" in here["next"]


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
    put_on_github(fake, {"IDEA.md": IDEA})
    fake.on("GET", path, answer)

    assert where_was_i.main(["--repo", "o/r"], api=fake.url) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert problem in captured.err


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
    "arguments", [[], ["--repo", "../r"], ["--repo", "o/r", "--folder", "."]]
)
def test_it_needs_exactly_one_place(arguments: list[str]) -> None:
    """Two places could disagree, so one has to be named."""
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
