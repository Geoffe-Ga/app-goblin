"""A trial spends only what it's told to, and reports what the model did."""

import json
import os
import subprocess  # nosec B404 - runs this repo's own workflow step
import sys
from pathlib import Path
from typing import Any

import pytest
import try_situations
import yaml

from tests.situations.test_run_situations import GREET_ADA, HELLO, make_app, record
from tests.test_skill_bundle import commit, git

__all__ = ["make_app"]

ROOT = Path(__file__).parents[2]
WORKFLOW = ROOT / ".github/workflows/situations.yml"

# Stands in for Claude Code: writes down how it was called, then prints the next
# of the replies it was given.
CLAUDE = """#!{python}
import json, os, pathlib, sys
home = pathlib.Path({home!r})
calls = json.loads((home / "calls.json").read_text())
calls.append(dict(
    words=sys.argv[1:], prompt=sys.stdin.read(), env=dict(os.environ),
    files=sorted(path.name for path in pathlib.Path().rglob("*") if path.is_file()),
    plugin=[
        sorted(path.name for path in pathlib.Path(folder).rglob("*") if path.is_file())
        for word, folder in zip(sys.argv, sys.argv[1:]) if word == "--plugin-dir"
    ],
))
(home / "calls.json").write_text(json.dumps(calls))
print((home / f"reply-{{len(calls)}}.txt").read_text())
print("a word on stderr", file=sys.stderr)
"""


class Claude:
    """The pretend Claude Code, and what was asked of it."""

    def __init__(self, home: Path) -> None:
        """Put it in a folder of its own."""
        self.home = home
        self.replies = 0
        (home / "calls.json").write_text("[]", encoding="utf-8")
        program = home / "claude"
        program.write_text(
            CLAUDE.format(python=sys.executable, home=str(home)), encoding="utf-8"
        )
        program.chmod(0o755)

    def will_print(self, *events: object) -> None:
        """Set what the next run prints, one event to a line."""
        self.replies += 1
        lines = [
            event if isinstance(event, str) else json.dumps(event) for event in events
        ]
        reply = self.home / f"reply-{self.replies}.txt"
        reply.write_text("\n".join(lines), encoding="utf-8")

    def will_do(self, cost: float = 0.25) -> None:
        """Have the next run greet Ada."""
        block = {"type": "tool_use", "name": "Bash", "input": {"command": HELLO}}
        answer = {"type": "tool_result", "content": "Hello Ada"}
        words = {"type": "text", "text": "Ada was greeted."}
        self.will_print(
            {"type": "system", "subtype": "init"},
            "5",
            {"type": "assistant", "message": {"content": [block]}},
            {"type": "user", "message": {"content": [answer]}},
            {"type": "assistant", "message": {"content": [{"type": "thinking"}]}},
            {"type": "assistant", "message": {"content": [words]}},
            finish(cost),
        )

    def will_judge(self, *verdicts: str, cost: float = 0.05) -> None:
        """Have the next run give these verdicts, in order."""
        answers = [
            {"number": number, "verdict": verdict, "why": "It said so."}
            for number, verdict in enumerate(verdicts, 1)
        ]
        self.will_print(finish(cost) | {"structured_output": {"answers": answers}})

    def calls(self) -> list[dict[str, Any]]:
        """Return how each run was called."""
        found = json.loads((self.home / "calls.json").read_text(encoding="utf-8"))
        assert isinstance(found, list)
        return found


def finish(cost: float) -> dict[str, object]:
    """Return the last event of a run that went well."""
    return {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "total_cost_usd": cost,
        "result": "Done.",
    }


@pytest.fixture(name="claude")
def make_claude(tmp_path_factory: pytest.TempPathFactory, monkeypatch: Any) -> Claude:
    """Put the pretend Claude Code first on the path."""
    claude = Claude(tmp_path_factory.mktemp("claude"))
    monkeypatch.setenv("PATH", f"{claude.home}{os.pathsep}{os.environ['PATH']}")
    return claude


@pytest.fixture(name="ready")
def make_ready(app: Path) -> Path:
    """Give the small app a plugin name."""
    manifest = app / "plugin/.claude-plugin/plugin.json"
    manifest.parent.mkdir()
    manifest.write_text('{"name": "hello-app"}', encoding="utf-8")
    return app


def test_nothing_runs_without_money(
    ready: Path, claude: Claude, capsys: pytest.CaptureFixture[str]
) -> None:
    assert try_situations.main(["greet"], ready) == 0

    assert not claude.calls()
    assert capsys.readouterr().out == (
        "greet/ada\nSituations: 1, with two model runs each. Nothing ran. "
        "Add --spend and a sum in US dollars to try them.\n"
    )


def test_a_skill_that_is_followed_passes(
    ready: Path, claude: Claude, capsys: pytest.CaptureFixture[str]
) -> None:
    claude.will_do()
    claude.will_judge("kept", "kept", "not reached")

    assert try_situations.main(["greet", "--spend", "2"], ready) == 0

    assert capsys.readouterr().out == (
        "greet/ada: passed, $0.30\n1 passed, 0 failed, 0 not tried.\n"
        "About $0.30 by Claude Code's own count, which isn't a bill.\n"
    )
    first, second = claude.calls()
    assert first["prompt"] == "/hello-app:greet Say hello to Ada"
    assert first["files"] == ["plan.md"]
    assert not second["files"]
    for part in (
        "Say hello to Ada",
        HELLO,
        "Hello Ada",
        "Said: Ada was greeted.",
        f"1. It ran: {HELLO} --name Ada",
        "2. Pass on what it prints.",
        "3. Never invent a name.",
    ):
        assert part in second["prompt"]


def test_each_run_is_held_to_what_is_left(ready: Path, claude: Claude) -> None:
    claude.will_do(cost=0.75)
    claude.will_judge("kept", "kept", "kept")

    try_situations.main(["greet", "--spend", "2"], ready)

    limits = [
        call["words"][call["words"].index("--max-budget-usd") + 1]
        for call in claude.calls()
    ]
    assert limits == ["2.00", "1.25"]


def test_claude_can_run_only_the_plugins_scripts(ready: Path, claude: Claude) -> None:
    claude.will_do()
    claude.will_judge("kept", "kept", "kept")

    try_situations.main(["greet", "--spend", "2"], ready)

    first, second = (call["words"] for call in claude.calls())
    plugin = first[first.index("--plugin-dir") + 1]
    assert first[first.index("--add-dir") + 1] == plugin
    assert first[first.index("--allowedTools") + 1 :] == [
        f"Bash(python3 {plugin}/scripts/greet.py *)",
        f'Bash(python3 "{plugin}/scripts/greet.py" *)',
        f"Bash(python3 -I {plugin}/scripts/greet.py *)",
        f'Bash(python3 -I "{plugin}/scripts/greet.py" *)',
        "--disallowedTools",
        f"Edit(/{plugin}/**)",
    ]
    assert "--allowedTools" not in second
    assert second[second.index("--tools") + 1] == ""
    for words in (first, second):
        assert {"--restricted", "--strict-mcp-config"} <= {*words}


def test_claude_works_on_a_copy_of_the_plugin(ready: Path, claude: Claude) -> None:
    claude.will_do()
    claude.will_judge("kept", "kept", "kept")

    try_situations.main(["greet", "--spend", "2"], ready)

    first, second = claude.calls()
    assert first["plugin"] == [["SKILL.md", "greet.py", "plugin.json"]]
    assert str(ready) not in " ".join(first["words"])
    assert "--add-dir" not in second["words"]


def test_claude_gets_no_other_key(
    ready: Path, claude: Claude, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "not for a trial")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "for a trial")
    claude.will_do()
    claude.will_judge("kept", "kept", "kept")

    try_situations.main(["greet", "--spend", "2"], ready)

    for call in claude.calls():
        assert "GH_TOKEN" not in call["env"]
        assert call["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "for a trial"
        assert not Path(call["env"]["GH_CONFIG_DIR"]).exists()


def test_a_broken_sentence_fails(
    ready: Path, claude: Claude, capsys: pytest.CaptureFixture[str]
) -> None:
    claude.will_do()
    claude.will_judge("kept", "kept", "broken")

    assert try_situations.main(["greet", "--spend", "2"], ready) == 1

    printed = capsys.readouterr().out
    assert "greet/ada: FAILED, $0.30" in printed
    assert '  Broke "Never invent a name.": It said so.\n' in printed
    assert "0 passed, 1 failed, 0 not tried." in printed


@pytest.mark.parametrize(
    ("verdicts", "problem"),
    [
        (["kept", "kept"], "The second Claude didn't answer for every step."),
        (["not reached"] * 3, "It ended before any step that was recorded."),
    ],
)
def test_a_verdict_that_settles_nothing_fails(
    ready: Path,
    claude: Claude,
    capsys: pytest.CaptureFixture[str],
    verdicts: list[str],
    problem: str,
) -> None:
    claude.will_do()
    claude.will_judge(*verdicts)

    assert try_situations.main(["greet", "--spend", "2"], ready) == 1

    assert problem in capsys.readouterr().out


def test_no_verdict_at_all_fails(
    ready: Path, claude: Claude, capsys: pytest.CaptureFixture[str]
) -> None:
    claude.will_do()
    claude.will_print(finish(0.05))

    assert try_situations.main(["greet", "--spend", "2"], ready) == 1

    assert "didn't answer for every step" in capsys.readouterr().out


def test_the_money_runs_out(
    ready: Path, claude: Claude, capsys: pytest.CaptureFixture[str]
) -> None:
    record(ready, GREET_ADA, "greet/bob")
    claude.will_do(cost=0.5)

    assert try_situations.main(["greet", "--spend", "0.5"], ready) == 1

    printed = capsys.readouterr().out
    assert "No money was left to judge it." in printed
    assert "0 passed, 1 failed, 1 not tried." in printed
    assert len(claude.calls()) == 1


@pytest.mark.parametrize("which", ["Claude", "The second Claude"])
def test_a_run_that_stops_early_fails(
    ready: Path, claude: Claude, capsys: pytest.CaptureFixture[str], which: str
) -> None:
    if which != "Claude":
        claude.will_do()
    stopped = {"subtype": "error_max_budget_usd", "is_error": True, "result": None}
    claude.will_print(finish(0.1) | stopped)

    assert try_situations.main(["greet", "--spend", "2"], ready) == 1

    assert f"{which} stopped: error_max_budget_usd" in capsys.readouterr().out


@pytest.mark.parametrize(
    "event",
    [
        {"foo": 1},
        {"type": ["assistant"]},
        {"type": "assistant"},
        {"type": "assistant", "message": "Hello"},
        {"type": "user", "message": {}},
        {"type": "user", "message": {"content": None}},
        {"type": "user", "message": {"content": "Hello"}},
    ],
)
def test_a_line_nobody_knows_never_hides_the_cost(
    ready: Path, claude: Claude, capsys: pytest.CaptureFixture[str], event: object
) -> None:
    claude.will_print(event, finish(0.25))
    claude.will_judge("kept", "kept", "kept")

    assert try_situations.main(["greet", "--spend", "2"], ready) == 0

    assert "About $0.30 by Claude Code's own count" in capsys.readouterr().out


@pytest.mark.parametrize(
    "event", ["not JSON", {"type": "result"}, finish(1) | {"total_cost_usd": None}]
)
def test_a_run_with_no_price_ends_the_trial(
    ready: Path, claude: Claude, capsys: pytest.CaptureFixture[str], event: object
) -> None:
    record(ready, GREET_ADA, "greet/bob")
    claude.will_print(event)

    assert try_situations.main(["greet", "--spend", "2"], ready) == 1

    printed = capsys.readouterr()
    assert "so nothing more was tried. It printed: a word on stderr" in printed.err
    assert "0 passed, 0 failed, 2 not tried." in printed.out


def test_a_run_that_hangs_ends_the_trial(
    ready: Path,
    claude: Claude,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    program = claude.home / "claude"
    program.write_text("#!/bin/sh\nexec sleep 60\n", encoding="utf-8")
    monkeypatch.setattr(try_situations, "TIME_LIMIT", 0.1)

    assert try_situations.main(["greet", "--spend", "2"], ready) == 1

    assert "A run took over 0.1 seconds" in capsys.readouterr().err


def test_claude_code_has_to_be_installed(
    ready: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(ready))

    assert try_situations.main(["greet", "--spend", "2"], ready) == 1

    assert "Claude Code isn't installed here." in capsys.readouterr().err


def test_only_a_changed_skill_is_tried(
    ready: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(ready, "init", "--quiet")
    commit(ready)

    assert try_situations.main(["--since", "HEAD"], ready) == 0
    assert capsys.readouterr().out == "No situations to try.\n"

    skill = ready / "plugin/skills/greet/SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "More.\n", encoding="utf-8")
    assert try_situations.main(["--since", "HEAD"], ready) == 0
    assert capsys.readouterr().out.startswith("greet/ada\n")


def test_a_wrong_name_or_commit_fails(
    ready: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert try_situations.main(["grete"], ready) == 1
    assert try_situations.main(["--since", "nowhere"], ready) == 1

    assert "Git can't compare with nowhere." in capsys.readouterr().err


@pytest.mark.parametrize(
    "words",
    [
        [],
        ["greet", "--since", "HEAD"],
        *(["greet", "--spend", money] for money in ("0", "-1", "nan", "inf", "x")),
    ],
)
def test_a_command_that_makes_no_sense_is_refused(
    ready: Path, claude: Claude, words: list[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        try_situations.main(words, ready)

    assert stop.value.code == 2
    assert not claude.calls()


def test_the_workflow_starts_only_by_hand_and_on_main() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))

    assert [*workflow["on"]] == ["workflow_dispatch"]
    assert workflow["on"]["workflow_dispatch"]["inputs"]["spend"]["default"] == ""
    assert workflow["permissions"] == {}
    assert workflow["jobs"]["try"]["if"] == "github.ref == 'refs/heads/main'"
    assert workflow["jobs"]["try"]["permissions"] == {"contents": "read"}


def run_workflow(
    repo: Path, skills: str = "", spend: str = ""
) -> subprocess.CompletedProcess[str]:
    """Run the workflow's last step with a python3 that only prints its words."""
    python = repo / "tools" / "python3"
    python.parent.mkdir()
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n', encoding="utf-8")
    python.chmod(0o755)
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["try"]["steps"]
    path = f"{python.parent}{os.pathsep}{os.environ['PATH']}"
    return subprocess.run(  # nosec B603 B607 - this repo's own step
        ["bash", "-e", "-c", steps[-1]["run"]],
        cwd=repo,
        env={"PATH": path, "SKILLS": skills, "SPEND": spend},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("skills", "spend", "expected"),
    [
        ("", "", ["--since", "{release}"]),
        ("", "5", ["--since", "{release}", "--spend", "5"]),
        ("start version", "", ["start", "version"]),
        ("$(touch x) *", "1; ls", ["$(touch", "x)", "*", "--spend", "1; ls"]),
    ],
)
def test_the_workflow_passes_on_what_was_typed(
    tmp_path: Path, skills: str, spend: str, expected: list[str]
) -> None:
    manifest = tmp_path / "plugin/.claude-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{\n  "version": "0.1.0",\n  "name": "a"\n}\n')
    git(tmp_path, "init", "--quiet")
    release = commit(tmp_path)
    manifest.write_text('{\n  "version": "0.1.0",\n  "name": "b"\n}\n')
    commit(tmp_path)

    result = run_workflow(tmp_path, skills, spend)

    assert result.returncode == 0
    assert result.stdout.splitlines() == [
        "scripts/try_situations.py",
        *(word.format(release=release) for word in expected),
    ]


def test_the_workflow_says_when_there_was_no_release(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("Hello\n", encoding="utf-8")
    git(tmp_path, "init", "--quiet")
    commit(tmp_path)

    result = run_workflow(tmp_path, spend="5")

    assert result.returncode == 1
    assert "No release was found. Name the skills to try." in result.stdout
    assert "try_situations.py" not in result.stdout
