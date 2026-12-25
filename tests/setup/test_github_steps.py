"""Each step on GitHub says what's on the screen, what to press and how it's checked."""

import re
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[2] / "plugin" / "skills" / "first-time-setup"
STEPS = (
    "Make a GitHub account",
    "Connect GitHub to Claude",
    "Install the Claude GitHub App",
)
PARTS = ("What they'll see", "What to press", "How you check it")


@pytest.fixture(name="sections")
def read_sections() -> dict[str, str]:
    """Return the page's sections by their headings, with the opening under ""."""
    page = (SKILL / "references" / "github.md").read_text(encoding="utf-8")
    opening, *rest = re.split(r"^## ", page, flags=re.MULTILINE)
    parts = (section.partition("\n") for section in rest)
    return {"": opening} | {heading: words for heading, _, words in parts}


@pytest.mark.parametrize("step", STEPS)
def test_a_step_leaves_nobody_guessing(sections: dict[str, str], step: str) -> None:
    """A step that lacks one of these is where a newcomer stops."""
    found = re.findall(r"^- \*\*([^*]+):\*\* \S", sections[step], re.MULTILINE)

    assert tuple(found) == PARTS
    assert re.search(r"^- .+https://", sections[step], re.MULTILINE)


def test_the_steps_come_in_the_order_they_are_done(sections: dict[str, str]) -> None:
    """An app can't be installed by somebody without an account."""
    assert [heading for heading in sections if heading in STEPS] == list(STEPS)


@pytest.mark.parametrize("step", STEPS[1:])
def test_a_check_is_the_script_and_never_their_word(
    sections: dict[str, str], step: str
) -> None:
    """An account can't be seen by itself, so connecting it is its check."""
    [check] = re.findall(
        r"^- \*\*How you check it:\*\* (.+)$", sections[step], re.MULTILINE
    )

    assert "setup_status.py" in check


def test_accounts_and_terms_stay_with_the_person(sections: dict[str, str]) -> None:
    """The goblin explains these and never does them."""
    assert "making the account, accepting GitHub's terms" in sections[""]
    assert "Never do it for them" in sections[""]
    assert "never ask for their password or a code" in sections[""]


def test_the_skill_leads_to_the_page() -> None:
    """A page that nothing points to is never read."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    rows = [row for row in skill.splitlines() if "(references/github.md)" in row]
    assert [row.split("|")[1].strip() for row in rows] == [
        "`GitHub account`",
        "`Claude GitHub App`",
    ]
