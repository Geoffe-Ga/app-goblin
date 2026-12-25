"""Nobody meets a price without knowing who charges it and how to stop it."""

from datetime import date, timedelta
from pathlib import Path

import cost_note
import pytest

READ = date(2026, 12, 24)
PAGE = """# What costs money

Run `${CLAUDE_PLUGIN_ROOT}/scripts/cost_note.py`.

## Keeping an app online (`hosting`)

- **What it costs:** $5 a month.
- **Who charges it:** The host.
- **How to stop it:** Press Cancel.
- **Read:** 2026-12-24 at https://example.com/prices

## Checks (`checks`)

- **What it costs:** Nothing.
- **Who charges it:** Nobody.
- **How to stop it:** There's nothing to stop.
- **Good to know:** They're quick.
- **Read:** 2026-12-20 at https://example.com/checks
"""


@pytest.fixture(name="costs")
def make_costs(tmp_path: Path) -> Path:
    """Write a page with two prices, read four days apart."""
    path = tmp_path / "costs.md"
    path.write_text(PAGE)
    return path


def run(costs: Path, *arguments: str, today: date = READ) -> int:
    """Run the script on a page, on a day of our choosing."""
    return cost_note.main([*arguments], costs, today)


def test_the_note_says_all_of_it(
    costs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person sees the price, who charges it, how to stop it and the source."""
    assert run(costs, "show", "hosting") == 0

    assert capsys.readouterr().out == (
        "Keeping an app online\n"
        "\n"
        "What it costs: $5 a month.\n"
        "Who charges it: The host.\n"
        "How to stop it: Press Cancel.\n"
        "\n"
        "Read at:\n"
        "- https://example.com/prices (2026-12-24)\n"
    )


@pytest.mark.parametrize("days, code", [(0, 0), (90, 0), (91, 1), (-1, 1)])
def test_a_price_lasts_ninety_days(
    costs: Path, capsys: pytest.CaptureFixture[str], days: int, code: int
) -> None:
    """After that it's read again, and a day that hasn't come is a mistake."""
    today = READ + timedelta(days=days)

    assert run(costs, "show", "hosting", today=today) == code

    captured = capsys.readouterr()
    assert ("$5" in captured.out) == (code == 0)
    assert ("https://example.com/prices was read on 2026-12-24" in captured.err) == (
        code == 1
    )


def test_an_old_price_stops_only_its_own_step(
    costs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The check looks at every step, and names just the old ones."""
    today = READ + timedelta(days=88)

    assert run(costs, "show", "hosting", today=today) == 0
    assert run(costs, "show", "checks", today=today) == 1
    capsys.readouterr()

    assert run(costs, "check", today=today) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Checks: https://example.com/checks" in captured.err
    assert "example.com/prices" not in captured.err


@pytest.mark.parametrize(
    "good, bad, reason",
    [
        ("- **Read:** 2026-12-24 at https://example.com/prices\n", "", "no source"),
        ("2026-12-24 at", "Yesterday at", "a day and an https address"),
        ("2026-12-24 at", "2026-13-24 at", "a day and an https address"),
        ("https://example.com/prices", "http://example.com", "an https address"),
        ("- **Who charges it:** The host.\n", "", "doesn't say: Who charges it."),
        ("- **How to stop it:** Press Cancel.\n", "", "doesn't say: How to stop it."),
        (" (`hosting`)", "", "needs a short name"),
        ("# What costs money\n", "It's $5 a month.\n", "above the first note"),
    ],
)
def test_a_price_without_its_facts_fails(
    costs: Path,
    capsys: pytest.CaptureFixture[str],
    good: str,
    bad: str,
    reason: str,
) -> None:
    """Every price has a source, a day, somebody who charges it and a way out."""
    costs.write_text(PAGE.replace(good, bad, 1))

    assert run(costs, "check") == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert reason in captured.err


def test_a_page_that_is_gone_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing page never reads as free."""
    assert run(tmp_path / "costs.md", "check") == 1
    assert "costs.md" in capsys.readouterr().err


def test_the_real_page_covers_every_paid_step(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Judged on the day its newest page was read, so time can't break this test."""
    notes = cost_note.read_notes(cost_note.COSTS.read_text(encoding="utf-8"))
    newest = max(source.day for note in notes.values() for source in note.sources)

    assert sorted(notes) == ["claude", "database", "github-checks", "railway"]
    assert cost_note.main(["check"], today=newest) == 0
    assert "Every price has a source" in capsys.readouterr().out


def test_the_note_admits_that_claude_usage_cannot_be_read() -> None:
    """A made-up figure would be worse than none."""
    notes = cost_note.read_notes(cost_note.COSTS.read_text(encoding="utf-8"))

    known = notes["claude"].parts["Good to know"]
    assert known.startswith("App Goblin can't read how much of the plan is used")
    assert "Settings, then Usage" in known


def test_the_start_skill_names_every_paid_step() -> None:
    """A step that's left out would come as a surprise on a bill."""
    skill = cost_note.COSTS.parents[1] / "skills" / "start" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    notes = cost_note.read_notes(cost_note.COSTS.read_text(encoding="utf-8"))

    assert "cost_note.py" in text
    assert [step for step in notes if f"`{step}`" not in text] == []
