"""The plugin does its work when the server is down."""

import json
import runpy
import socket
import sys
from pathlib import Path
from typing import NoReturn
from urllib.parse import urlsplit

import pytest

PLUGIN = Path(__file__).parents[2] / "plugin"
SCRIPTS = PLUGIN / "scripts"


def unreachable(*_args: object, **_kwargs: object) -> NoReturn:
    """Stand in for a network with nothing on it."""
    raise ConnectionError


@pytest.mark.parametrize("script", sorted(SCRIPTS.glob("*.py")), ids=lambda p: p.name)
def test_each_script_starts_with_no_network(
    script: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A script that asked the server first would stop here."""
    monkeypatch.setattr(socket, "socket", unreachable)
    monkeypatch.setattr(sys, "argv", [script.name, "--help"])

    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(script), run_name="__main__")

    assert stopped.value.code == 0
    assert capsys.readouterr().out


def test_nothing_in_the_plugin_calls_the_server_by_its_address() -> None:
    """In a Duet task only the plugin's connection gets there, and a command doesn't."""
    settings = PLUGIN / ".mcp.json"
    held = json.loads(settings.read_text(encoding="utf-8"))["mcpServers"]
    [host] = [urlsplit(server["url"]).netloc for server in held.values()]
    naming = [
        path.relative_to(PLUGIN).as_posix()
        for path in sorted(PLUGIN.rglob("*"))
        if path.is_file() and path != settings and host.encode() in path.read_bytes()
    ]

    assert host
    assert not naming
