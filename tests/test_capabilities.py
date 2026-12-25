"""A session is told what works here, and a yes is never a guess."""

import subprocess  # nosec B404 - runs this repo's own script
import sys
from pathlib import Path

import capabilities
import pytest
from goblin.github.client import Client, GitHubError

SCRIPT = Path(__file__).parent.parent / "plugin" / "scripts" / "capabilities.py"


@pytest.fixture(name="asked")
def answer_for_github(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Let GitHub answer without a network, and record what it was asked."""
    asked: list[tuple[str, str]] = []

    def request(_client: Client, method: str, path: str) -> dict[str, str]:
        asked.append((method, path))
        return {}

    monkeypatch.setattr(Client, "request", request)
    return asked


def refuse(monkeypatch: pytest.MonkeyPatch, status: int | None, reason: str) -> None:
    """Make every request to GitHub fail this way."""

    def request(*_: object) -> None:
        raise GitHubError(status, reason)

    monkeypatch.setattr(Client, "request", request)


def lines(capsys: pytest.CaptureFixture[str], *arguments: str) -> dict[str, str]:
    """Run the script's main and return each ability with what it says."""
    assert capabilities.main(list(arguments)) == 0
    printed = capsys.readouterr().out.splitlines()
    return dict(line.split(": ", 1) for line in printed)


def test_every_ability_is_yes_when_each_one_is_seen(
    asked: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Tool names count whatever their app puts in front of them."""
    monkeypatch.setenv("GH_TOKEN", "key")
    tools = "Bash, mcp__pages__publish_files,mcp__chat__start_thread_session"

    assert lines(capsys, "--tools", tools) == {
        "code": "yes (this script ran)",
        "github": "yes (it answered, but each repo needs its own check)",
        "page": "yes (with publish_files)",
        "threads": "yes (with start_thread_session)",
    }
    assert asked == [("GET", "/rate_limit")]


@pytest.mark.parametrize(
    ("status", "reason", "said"),
    [
        (None, "timed out", "no (GitHub gave no answer: timed out)"),
        (401, "Bad\ncredentials", "no (GitHub answered 401: Bad credentials)"),
    ],
)
def test_github_out_of_reach_is_a_no_with_the_reason(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    status: int | None,
    reason: str,
    said: str,
) -> None:
    """The reason stays on its line, so it can't pose as another ability."""
    monkeypatch.setenv("GH_TOKEN", "key")
    refuse(monkeypatch, status, reason)

    assert lines(capsys)["github"] == said


def test_github_without_a_key_is_a_no_and_is_not_asked(
    asked: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """There's nothing to try."""
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    assert lines(capsys)["github"] == "no (this session has no GitHub key)"
    assert not asked


def test_second_key_name_works_too(
    asked: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """GitHub's own tools read both names, so this does too."""
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "key")

    assert lines(capsys)["github"].startswith("yes")
    assert len(asked) == 1


@pytest.mark.usefixtures("asked")
@pytest.mark.parametrize(
    ("arguments", "said"),
    [
        ([], "unknown (run this again with --tools)"),
        (["--tools", ""], "no (none of Claude's tools here does it)"),
        (
            ["--tools", "Bash,Artifacts,my_start_thread_session"],
            "no (none of Claude's tools here does it)",
        ),
    ],
)
def test_tool_that_was_not_seen_is_never_a_yes(
    capsys: pytest.CaptureFixture[str], arguments: list[str], said: str
) -> None:
    """Without a list the answer is unknown, and a near match isn't a match."""
    answers = lines(capsys, *arguments)

    assert answers["page"] == answers["threads"] == said


def test_script_runs_from_any_folder(tmp_path: Path) -> None:
    """Skills run it from the person's project, here with no key and no network."""
    result = subprocess.run(  # nosec B603 - fixed command, no outside input
        [sys.executable, str(SCRIPT)],
        cwd=tmp_path,
        env={},
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.startswith("code: yes (this script ran)\ngithub: no (")
