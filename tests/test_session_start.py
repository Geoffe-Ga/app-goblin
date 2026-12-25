"""A new session gets one short line about App Goblin, and never a failure."""

import json
import subprocess  # nosec B404 - runs this repo's own script
import sys
from pathlib import Path

import pytest
import session_start

import app_goblin

PLUGIN = Path(__file__).parent.parent / "plugin"
SCRIPT = "scripts/session_start.py"
MOST_CHARACTERS = 300


def make_plugin(root: Path, manifest: str) -> Path:
    """Write a plugin folder that holds only this manifest."""
    folder = root / ".claude-plugin"
    folder.mkdir()
    (folder / "plugin.json").write_text(manifest, encoding="utf-8")
    return root


def line_added(printed: str) -> str:
    """Return the line Claude gets, after checking that nothing else is there."""
    assert len(printed) < MOST_CHARACTERS
    output = json.loads(printed)
    line = output["hookSpecificOutput"]["additionalContext"]
    assert isinstance(line, str)
    assert output == {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": line,
        }
    }
    assert "\n" not in line
    return line


def test_hook_runs_the_script_for_a_new_session() -> None:
    """The hook starts on a new or cleared session and names a shipped script."""
    config = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))

    (group,) = config["hooks"]["SessionStart"]
    (hook,) = group["hooks"]

    assert list(config["hooks"]) == ["SessionStart"]
    assert group["matcher"] == "startup|clear"
    assert hook == {
        "type": "command",
        "command": "python3",
        "args": [f"${{CLAUDE_PLUGIN_ROOT}}/{SCRIPT}"],
        "timeout": 5,
    }
    assert (PLUGIN / SCRIPT).is_file()


def test_script_answers_from_any_folder(tmp_path: Path) -> None:
    """Claude runs it from the person's project and sends the event on stdin."""
    result = subprocess.run(  # nosec B603 - fixed command, no outside input
        [sys.executable, str(PLUGIN / SCRIPT)],
        cwd=tmp_path,
        input='{"hook_event_name": "SessionStart", "source": "startup"}',
        capture_output=True,
        text=True,
        check=True,
    )

    assert f"App Goblin {app_goblin.__version__} " in line_added(result.stdout)
    assert result.stderr == ""


def test_line_names_the_version_and_what_to_say(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The line holds the manifest's version and both ways in."""
    exit_code = session_start.main(make_plugin(tmp_path, '{"version": "9.8.7"}'))

    assert exit_code == 0
    assert line_added(capsys.readouterr().out) == (
        "App Goblin 9.8.7 is installed. "
        'To use it, say "build me an app" or "where were we".'
    )


@pytest.mark.parametrize(
    "manifest",
    [
        "not json",
        "[]",
        "{}",
        '{"version": 1}',
        '{"version": "9\\n9"}',
        pytest.param(json.dumps({"version": "9" * 1000 + ".0.0"}), id="huge"),
        pytest.param(json.dumps({"version": "\u0661.\u0662.\u0663"}), id="not ascii"),
        pytest.param("[" * 200_000, id="nested"),
    ],
)
def test_damaged_manifest_still_gets_a_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], manifest: str
) -> None:
    """A broken install says how to repair it and doesn't stop the session."""
    exit_code = session_start.main(make_plugin(tmp_path, manifest))

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    assert line_added(captured.out) == (
        "App Goblin is installed but damaged. Remove the plugin and add it again."
    )


def test_missing_manifest_still_gets_a_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A manifest that isn't there gets the same line."""
    assert session_start.main(tmp_path) == 0
    assert "add it again" in line_added(capsys.readouterr().out)


def test_longest_version_still_fits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The longest version that's accepted leaves the line under its limit."""
    longest = ".".join(["9" * 9] * 3)

    session_start.main(make_plugin(tmp_path, json.dumps({"version": longest})))

    assert f"App Goblin {longest} is installed" in line_added(capsys.readouterr().out)
