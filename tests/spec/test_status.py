"""Nothing gets built from a spec that the person hasn't trimmed."""

import json
from pathlib import Path
from typing import Any

import pytest
import spec
from goblin.approvals.source import Source, Yes
from goblin.approvals.store import ask, record

MESSAGE = "msg_1"
WIDE = "SPEC.md is still the widest version, and that isn't the plan. "
SLIDER = "Next: the scope slider, with the scope-slider skill."
SETTLE = " Next: settle that, and get their yes to SPEC.md and SCOPE.md."


@pytest.fixture(name="wide")
def make_wide_app(app: Path, held: dict[str, Any]) -> Path:
    """Make an app whose full spec was just written."""
    path = app / "docs/goblin/spec.json"
    path.write_text(json.dumps(held), encoding="utf-8")
    assert spec.main(["write", "--folder", str(app)]) == 0
    return app


@pytest.fixture(name="trimmed")
def make_trimmed_app(wide: Path) -> Path:
    """Make an app whose scope is set, and shown to the person."""
    kept = wide / "docs/goblin"
    (kept / "SPEC.md").write_text("**This is the plan.**\n", encoding="utf-8")
    (kept / "SCOPE.md").write_text("Booking: Lean\n", encoding="utf-8")
    ask(wide, "scope")
    return wide


def is_ready(app: Path, *message: str) -> bool:
    """Ask whether building may start."""
    return spec.main(["ready", "--folder", str(app), *message]) == 0


def test_a_spec_that_was_never_sized_gets_a_no(
    wide: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The no comes with the next step, whatever message is named."""
    assert not is_ready(wide, "--message", MESSAGE)
    assert capsys.readouterr().err == (f"No, nothing gets built yet. {WIDE}{SLIDER}\n")


def test_a_chosen_scope_waits_for_a_yes(
    trimmed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Moving the sliders isn't a yes to the plan that came out."""
    assert not is_ready(trimmed)

    said = capsys.readouterr().err
    assert said.startswith("No, nothing gets built yet. No scope yes is recorded. ")
    assert said.endswith(f"{SETTLE}\n")


def test_a_yes_to_the_plan_opens_the_next_step(
    trimmed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only with the message that said it, which the caller has read."""
    record(trimmed, "scope", Yes(MESSAGE, Source.CHAT))
    capsys.readouterr()

    assert is_ready(trimmed, "--message", MESSAGE)
    assert capsys.readouterr().out == (
        "Yes. SPEC.md holds the scope they chose and said yes to. Build only that.\n"
    )
    assert not is_ready(trimmed)
    assert not is_ready(trimmed, "--message", "msg_2")


def test_a_change_after_the_yes_closes_it_again(
    trimmed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """They said yes to other words."""
    record(trimmed, "scope", Yes(MESSAGE, Source.CHAT))
    with (trimmed / "docs/goblin/SCOPE.md").open("a", encoding="utf-8") as page:
        page.write("Sign-in: Bloated\n")

    assert not is_ready(trimmed, "--message", MESSAGE)
    assert "SCOPE.md changed after the scope yes." in capsys.readouterr().err


def test_a_yes_to_the_wide_page_opens_nothing(
    trimmed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An older SCOPE.md stays behind when the full page is made again."""
    (trimmed / "docs/goblin/SPEC.md").unlink()
    assert spec.main(["write", "--folder", str(trimmed)]) == 0
    ask(trimmed, "scope")
    record(trimmed, "scope", Yes(MESSAGE, Source.CHAT))
    capsys.readouterr()

    assert not is_ready(trimmed, "--message", MESSAGE)
    assert WIDE + SLIDER in capsys.readouterr().err


def test_a_missing_page_opens_nothing(trimmed: Path) -> None:
    """There's nothing to build from."""
    (trimmed / "docs/goblin/SPEC.md").unlink()

    assert not is_ready(trimmed, "--message", MESSAGE)
