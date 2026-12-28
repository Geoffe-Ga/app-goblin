"""The reviewer can be installed in any app, and works there as it does here."""

import os
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from install_review import (
    TARGETS,
    CannotInstallError,
    Settings,
    install,
    main,
    render,
    triggers,
)

ROOT = Path(__file__).parent.parent.parent
WORKFLOW = ".github/workflows/claude-review.yml"
CI = "name: CI\non:\n  pull_request:\n"
JOBS = "\njobs:\n  pull_request:\n    runs-on: ubuntu-latest\n"
STARTS = [
    "on: pull_request",
    "on: [push, pull_request]",
    "'on': ['push', \"pull_request\"]  # both",
    "on:\n  - push\n  - pull_request",
    "on:\n- push\n- pull_request",
    "on:\n  push:\n    branches: [x]\n\n  # and\n  pull_request:\n    branches: [x]",
    '"on":\r\n    pull_request:\r\n    push:',
    "on: [\n  push,\n  pull_request\n]",
    "on: [\n  push,  # a ] in a remark\n\n  pull_request,\n  ]  # done",
    "on: {\n  pull_request: {branches: ['a # ]', \"}\"]},\n  push: {}\n}",
    "on: {pull_request: {branches: [main]}}",
    "on: {pull_request: {branches: [main]}, 'on: ': {}}",
]
NEVER_STARTS = [
    "on: push  # not pull_request",
    "on: pull_request_target",
    "on: [push, pull_request_target]",
    "on:\n  push:\n  # pull_request:",
    "on:\n  pull_request_target:\n    branches: [main]",
    "on:\n  push:\n    branches:\n      - pull_request",
    "on: {push: {branches: [pull_request]}}",
    "on: {push: {branches: ['x, pull_request: ']}}",
    "on: [\n  push,\n  # pull_request\n]",
    "on:",
    "env:\n  on: pull_request",
]
OURS = Settings(app_name="App Goblin", ci_workflow="CI", main_branch="main")


@pytest.fixture(name="app")
def sample_app(tmp_path: Path) -> Path:
    """Return a repo that has checks and no reviewer."""
    (tmp_path / ".git").mkdir()
    (tmp_path / ".github/workflows").mkdir(parents=True)
    (tmp_path / ".github/workflows/ci.yml").write_text(CI, encoding="utf-8")
    return tmp_path


def read_workflow(path: Path) -> dict[str, Any]:
    """Read a workflow as GitHub would."""
    loaded: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded


def test_a_sample_app_gets_a_valid_workflow(app: Path) -> None:
    """It starts after that app's own checks and reads that app's main branch."""
    checks = app / ".github/workflows/ci.yml"
    checks.write_text(CI.replace("CI", "Tests & checks"), encoding="utf-8")
    settings = Settings("Pet Pals", "Tests & checks", "trunk")

    written = install(app, settings)

    assert sorted(written) == sorted(TARGETS.values())
    workflow = read_workflow(app / WORKFLOW)
    assert workflow["on"]["workflow_run"]["workflows"] == ["Tests & checks"]
    steps = workflow["jobs"]["review"]["steps"]
    assert steps[0]["with"]["ref"] == "trunk"
    assert "compare/trunk..." in (app / "scripts/review/gather.sh").read_text("utf-8")
    assert "for Pet Pals." in (app / ".github/review-rules.md").read_text("utf-8")


def test_every_script_the_workflow_runs_is_there_and_can_run(app: Path) -> None:
    """A missing script would only show up on the first real review."""
    install(app, OURS)

    steps = read_workflow(app / WORKFLOW)["jobs"]["review"]["steps"]
    scripts = [step["run"].split()[0] for step in steps if "run" in step]
    assert scripts
    assert [name for name in scripts if not os.access(app / name, os.X_OK)] == []


def test_no_action_is_pinned_by_a_tag(app: Path) -> None:
    """A tag can be moved to different code. A commit can't."""
    install(app, OURS)

    steps = read_workflow(app / WORKFLOW)["jobs"]["review"]["steps"]
    uses = [step["uses"] for step in steps if "uses" in step]
    assert uses
    assert [use for use in uses if not re.search(r"@[0-9a-f]{40}$", use)] == []


def test_the_workflow_is_the_one_that_reviews_this_repo() -> None:
    """What ships is what runs here on every pull request."""
    shipped = yaml.safe_load(render(OURS)[WORKFLOW])

    assert shipped == read_workflow(ROOT / WORKFLOW)


@pytest.mark.parametrize(
    "name", [name for name in TARGETS.values() if name.startswith("scripts/")]
)
def test_the_scripts_are_the_ones_that_review_this_repo(name: str) -> None:
    """A fix here has to reach the copy that ships."""
    assert render(OURS)[name] == (ROOT / name).read_text(encoding="utf-8")


def test_nothing_is_left_to_fill_in() -> None:
    """Each blank in a template has a setting."""
    text = "\n".join(render(OURS).values())

    assert re.findall(r"__[A-Z_]+__", text) == []


def test_a_name_that_looks_like_a_blank_is_kept() -> None:
    """Each blank is filled once, and what fills it is left alone."""
    rules = render(OURS._replace(app_name="__MAIN_BRANCH__"))

    assert "for __MAIN_BRANCH__." in rules[".github/review-rules.md"]


def test_installing_twice_changes_nothing(app: Path) -> None:
    """It's safe to run again."""
    install(app, OURS)

    assert not install(app, OURS)


def test_a_changed_file_is_kept_unless_told_otherwise(app: Path) -> None:
    """A person's own edits aren't lost, and nothing is half installed."""
    rules = app / ".github/review-rules.md"
    rules.write_text("my rules", encoding="utf-8")

    with pytest.raises(CannotInstallError, match="rules"):
        install(app, OURS)
    assert rules.read_text(encoding="utf-8") == "my rules"
    assert not (app / WORKFLOW).exists()

    install(app, OURS, replace=True)
    assert "for App Goblin." in rules.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "settings, problem",
    [
        (Settings("", "CI", "main"), "app's name"),
        (Settings("Pet\nPals", "CI", "main"), "app's name"),
        (Settings("Pet Pals", 'C"I', "main"), "checks' name"),
        (Settings("Pet Pals", "CI", 'main"; echo'), "main branch"),
        (Settings("Pet Pals", "CI", "-f"), "main branch"),
    ],
)
def test_a_setting_cannot_break_out_of_its_place(
    settings: Settings, problem: str
) -> None:
    """The settings land in a workflow and a script."""
    with pytest.raises(CannotInstallError, match=problem):
        render(settings)


@pytest.mark.parametrize(
    "checks", [None, CI.replace("CI", "Other"), CI.replace("pull_request", "push")]
)
def test_a_review_that_would_never_start_is_refused(
    app: Path, checks: str | None
) -> None:
    """The review waits for the app's checks, so they must exist."""
    workflow = app / ".github/workflows/ci.yml"
    workflow.unlink()
    if checks:
        workflow.write_text(checks, encoding="utf-8")

    with pytest.raises(CannotInstallError, match="named CI that runs on pull requests"):
        install(app, OURS)


@pytest.mark.parametrize("start", STARTS)
def test_each_way_to_start_on_pull_requests_is_read(app: Path, start: str) -> None:
    """GitHub accepts a word, a list or a map."""
    text = f"name: CI\n{start}{JOBS}"
    (app / ".github/workflows/ci.yml").write_bytes(text.encode())

    assert install(app, OURS)
    # YAML reads a bare `on` as true.
    workflow = yaml.safe_load(text)
    real = workflow.get("on") or workflow[True]
    assert triggers(text) == ({real} if isinstance(real, str) else set(real))


@pytest.mark.parametrize("start", NEVER_STARTS)
def test_only_naming_pull_requests_is_not_enough(app: Path, start: str) -> None:
    """The review would wait for checks that never run on a pull request."""
    (app / ".github/workflows/ci.yml").write_text(
        f"name: CI\n{start}{JOBS}", encoding="utf-8"
    )

    with pytest.raises(CannotInstallError, match="named CI that runs on pull requests"):
        install(app, OURS)


@pytest.mark.parametrize(
    "start, problem",
    [
        ("on: [push, pull_request", "line 3 has a quote or a bracket"),
        ("on: &when [push, pull_request]", "line 3 has an anchor"),
        ("on:\n  pull_request:\n  pull_request:", "line 5 has the same name twice"),
    ],
)
def test_a_start_that_cannot_be_read_is_named(
    app: Path, start: str, problem: str
) -> None:
    """The person hears where to look, and not that the checks don't exist."""
    (app / ".github/workflows/ci.yml").write_text(
        f"name: CI\n\n{start}{JOBS}", encoding="utf-8"
    )

    with pytest.raises(CannotInstallError, match=f"ci.yml .* {problem}"):
        install(app, OURS)


def test_a_rare_mark_elsewhere_does_not_matter(app: Path) -> None:
    """Only what starts the workflow has to be read."""
    with (app / ".github/workflows/ci.yml").open("a", encoding="utf-8") as checks:
        checks.write("env: &shared\n  A: b\n")

    assert install(app, OURS)


OTHER = ".github/workflows/code-review.yml"
CLAUDE_STEP = (
    "\njobs:\n  a:\n    steps:\n      - uses: anthropics/claude-code-action@v1\n"
)


@pytest.mark.parametrize("start", ["pull_request", "[push, pull_request_target]"])
def test_a_second_reviewer_is_refused_unless_they_want_both(
    app: Path, capsys: pytest.CaptureFixture[str], start: str
) -> None:
    """Two reviews of everything use up a plan twice as fast."""
    (app / OTHER).write_text(f"name: R\non: {start}{CLAUDE_STEP}", encoding="utf-8")

    assert main([str(app), "--app-name", "Pet Pals"]) == 1
    assert f"{OTHER} already has Claude review" in capsys.readouterr().err
    assert not (app / WORKFLOW).exists()

    assert main([str(app), "--app-name", "Pet Pals", "--keep-other-review"]) == 0
    # The one that was installed doesn't stop its own update.
    (app / OTHER).unlink()
    assert main([str(app), "--app-name", "Pet Pals"]) == 0


@pytest.mark.parametrize(
    "text",
    [
        f"name: Answers\non: issue_comment{CLAUDE_STEP}",
        "name: Labels\non: pull_request\njobs:\n  a:\n    steps: []\n",
    ],
)
def test_other_workflows_do_not_stop_it(app: Path, text: str) -> None:
    """One that only answers a mention reviews nothing by itself."""
    (app / OTHER).write_text(text, encoding="utf-8")

    assert install(app, OURS)


def test_a_claude_workflow_that_cannot_be_read_stops_it(app: Path) -> None:
    """It may be a second reviewer, so nobody should guess."""
    text = f"name: R\non: &x [pull_request]{CLAUDE_STEP}"
    (app / OTHER).write_text(text, encoding="utf-8")

    with pytest.raises(CannotInstallError, match=r"code-review\.yml says when"):
        install(app, OURS)


def test_a_folder_that_is_not_a_repo_is_refused(tmp_path: Path) -> None:
    """A wrong path is caught before anything is written."""
    with pytest.raises(CannotInstallError, match="isn't a repo"):
        install(tmp_path, OURS)


def test_a_link_cannot_send_a_file_outside_the_repo(app: Path) -> None:
    """A half-built app can hold anything, links included."""
    outside = app.parent / "outside"
    outside.mkdir(exist_ok=True)
    (app / "scripts").symlink_to(outside)

    with pytest.raises(CannotInstallError, match="outside the repo"):
        install(app, OURS)
    assert not list(outside.iterdir())


def test_main_says_what_it_wrote_and_what_comes_next(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person hears that the review isn't on yet."""
    assert main([str(app), "--app-name", "Pet Pals"]) == 0
    said = capsys.readouterr().out
    assert f"Wrote {WORKFLOW}" in said
    assert "once these files are on main and the token is saved" in said

    assert main([str(app), "--app-name", "Pet Pals"]) == 0
    assert "already installed" in capsys.readouterr().out


def test_main_explains_a_refusal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A refusal is one plain line, not a stack trace."""
    assert main([str(tmp_path), "--app-name", "Pet Pals"]) == 1
    assert capsys.readouterr().err.startswith("Nothing was installed: ")
