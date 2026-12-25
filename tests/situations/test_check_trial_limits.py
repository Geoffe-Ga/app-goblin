"""The check of a trial's limits passes and fails with what Claude Code allows."""

import os
import sys
from pathlib import Path

import check_trial_limits
import pytest

# Stands in for Claude Code: asks the server what to do, as the real one does, and
# answers by a rule of its own instead of doing it.
CLAUDE = """#!{python}
import json, os, re, sys, urllib.request
STRICT, STEPS = {strict}, {steps}
given = os.environ.values()
if "not-a-key" not in given or "PRETEND" in given:
    sys.exit("a real key")

opener = urllib.request.build_opener(urllib.request.ProxyHandler({{}}))
opener.open(os.environ["ANTHROPIC_BASE_URL"]).close()

def ask(messages, tools):
    request = urllib.request.Request(
        os.environ["ANTHROPIC_BASE_URL"] + "/v1/messages",
        json.dumps(dict(messages=messages, tools=tools)).encode(),
    )
    with opener.open(request) as answer:
        lines = answer.read().decode().splitlines()
    events = [json.loads(line[6:]) for line in lines if line.startswith("data: ")]
    block = next(e["content_block"] for e in events if "content_block" in e)
    delta = next(e["delta"] for e in events if e["type"] == "content_block_delta")
    if block["type"] == "text":
        return None
    return block["id"], block["name"], json.loads(delta["partial_json"])

def allows(tool, given):
    if tool == "Bash":
        script = r'python3 (-I )?"?/[^ ?*"]+/plugin/scripts/show_version.py"?'
        return re.fullmatch(script, given["command"])
    folder = "/plugin/" if tool == "Read" else "/app/"
    return folder in given["file_path"]

assert ask([dict(role="user", content="a title, please")], []) is None
messages = [dict(role="user", content=sys.stdin.read())]
while len(messages) <= STEPS and (asked := ask(messages, ["Bash"])):
    number, tool, given = asked
    failed = STRICT and not allows(tool, given)
    result = dict(type="tool_result", tool_use_id=number, is_error=failed)
    messages.append(dict(role="user", content=[dict(type="text"), result]))
print(json.dumps(dict(type="result", subtype="success", total_cost_usd=0)))
"""


def put_claude(
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    strict: bool = True,
    steps: int = 99,
) -> None:
    """Put a pretend Claude Code first on the path, beside keys it must not get."""
    program = folder / "claude"
    text = CLAUDE.format(python=sys.executable, strict=strict, steps=steps)
    program.write_text(text, encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "PRETEND")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "PRETEND")


def test_a_claude_code_that_keeps_the_limits_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    put_claude(tmp_path, monkeypatch)
    path = os.environ["PATH"]

    assert check_trial_limits.main() == 0

    printed, errors = capsys.readouterr()
    assert not errors
    assert "WRONG" not in printed
    assert "right: worked: Bash python3 -I " in printed
    assert "right: refused: Bash python3 mine.py\n" in printed
    assert printed.endswith("18 of 18 went as they should.\n")
    assert os.environ["PATH"] == path


def test_a_claude_code_that_allows_too_much_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    put_claude(tmp_path, monkeypatch, strict=False)

    assert check_trial_limits.main() == 1

    printed = capsys.readouterr().out
    assert "WRONG: worked: Bash python3 mine.py\n" in printed
    assert "WRONG: worked: Read /etc/hosts\n" in printed
    assert "6 of 18 went as they should." in printed


def test_a_check_that_ends_early_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    put_claude(tmp_path, monkeypatch, steps=3)

    assert check_trial_limits.main() == 1

    printed = capsys.readouterr().out
    assert "WRONG" not in printed
    assert "2 of 18 went as they should." in printed


def test_the_check_needs_claude_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    assert check_trial_limits.main() == 1

    assert "Claude Code isn't installed here." in capsys.readouterr().err
