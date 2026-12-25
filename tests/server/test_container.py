"""The container starts this server, and keeps nobody's address."""

import json
import re
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).parents[2]


def start_command() -> str:
    """Read the shell command that the container runs."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    (line,) = re.findall(r"^CMD (.+)$", dockerfile, flags=re.MULTILINE)
    shell, flag, command = json.loads(line)
    assert (shell, flag) == ("sh", "-c")
    return str(command)


def test_starts_the_app_that_the_tests_cover() -> None:
    """A renamed function fails here, and not first on the host."""
    module, factory = re.findall(r"--factory (\S+):(\S+)", start_command())[0]

    assert callable(getattr(import_module(module), factory))


def test_keeps_no_access_log_and_listens_where_the_host_says() -> None:
    """The log would hold callers' addresses, and Railway picks the port."""
    command = start_command()

    assert "--no-access-log" in command
    assert "--host 0.0.0.0 --port ${PORT:-8000}" in command


def test_does_not_run_as_root() -> None:
    """A break-in would get as little as possible."""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert re.findall(r"^USER (\S+)$", dockerfile, flags=re.MULTILINE) == ["goblin"]
