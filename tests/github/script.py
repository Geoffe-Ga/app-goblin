"""Run the GitHub helper the way a skill does."""

import json
from typing import Any

import github
import pytest

from tests.github.fake import FakeGitHub


def run(fake: FakeGitHub, capsys: pytest.CaptureFixture[str], *command: str) -> Any:
    """Run a command that should work, and return its answer."""
    code = github.main(list(command), api=fake.url)
    captured = capsys.readouterr()
    assert (code, captured.err) == (0, "")
    return json.loads(captured.out)
