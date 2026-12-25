"""Tests for app_goblin.main module."""

import pytest

from app_goblin.main import main


def test_main_prints_its_greeting(capsys: pytest.CaptureFixture[str]) -> None:
    """The command says hello and nothing else."""
    main()

    assert capsys.readouterr().out == "Hello from app-goblin!\n"
