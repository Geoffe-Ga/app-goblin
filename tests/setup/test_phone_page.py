"""Nobody with only a phone is sent down a way that nobody has tried."""

import re
from pathlib import Path

import pytest
import setup_status

ROOT = Path(__file__).parents[2]
PAGES = ROOT / "plugin" / "skills" / "first-time-setup" / "references"
PROOF = ROOT / "docs" / "proof"


@pytest.fixture(name="phone")
def read_page() -> str:
    """Return what the goblin goes by for somebody with only a phone."""
    return (PAGES / "phone.md").read_text(encoding="utf-8")


def test_an_untested_way_is_called_untested(phone: str) -> None:
    """Until the trial has a result, both pages say that there's none."""
    proven = "**Not proven yet.**" not in (PROOF / "phone-only.md").read_text(
        encoding="utf-8"
    )

    assert proven or "has been tested yet" in phone
    assert proven or "don't send them there as if it did" in phone


def test_building_goes_on_without_a_token(phone: str) -> None:
    """The person hears what works before what doesn't."""
    assert "Nothing stops." in phone
    assert "they press **Merge**" in phone
    assert "(first-pull-request.md)" in phone
    assert "(token.md)" in phone


def test_a_yes_in_the_chat_is_for_one_change(phone: str) -> None:
    """Without a reviewer, the person's look is the only one a change gets."""
    assert "merge that one change" in phone
    assert "as it stood when they read your summary" in phone


def test_a_review_that_cannot_come_holds_nothing_up(phone: str) -> None:
    """It stays pending on every pull request until there's a token."""
    assert "`Claude review` stays pending" in phone
    assert "Don't wait for it" in phone


def test_the_token_page_leads_here() -> None:
    """Somebody without a computer reads that page first."""
    assert "(phone.md)" in (PAGES / "token.md").read_text(encoding="utf-8")


def test_the_newcomer_trial_uses_the_names_the_goblin_uses() -> None:
    """Whoever watches can match what they see with the script's answer."""
    sheet = (PROOF / "first-time-setup.md").read_text(encoding="utf-8")
    names = [name for name, _ in setup_status.CHECKS]

    listed = re.findall(r"^\d\. (.+)$", sheet, re.MULTILINE)
    assert listed == names[: names.index("First pull request") + 1]
