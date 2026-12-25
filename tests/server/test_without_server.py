"""The plugin does its work when the server is down."""

import runpy
import socket
import sys
from pathlib import Path
from typing import NoReturn

import pytest

SCRIPTS = Path(__file__).parents[2] / "plugin" / "scripts"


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
