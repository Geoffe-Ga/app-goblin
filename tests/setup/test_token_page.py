"""The token goes from the person's screen into GitHub, and never through the chat."""

import re
from pathlib import Path

import pytest

SKILLS = Path(__file__).parents[2] / "plugin" / "skills"
OWN = "On their own computer, with claude setup-token"
COMMAND = "On their own computer, with /install-github-app"
BORROWED = "On a borrowed computer"
LEAKED = "If the token turns up in the chat"
FORM = "https://github.com/OWNER/REPO/settings/secrets/actions/new"


@pytest.fixture(name="sections")
def read_sections() -> dict[str, str]:
    """Return the page's sections by their headings, with the opening under ""."""
    page = SKILLS / "first-time-setup" / "references" / "token.md"
    opening, *rest = re.split(
        r"^## ", page.read_text(encoding="utf-8"), flags=re.MULTILINE
    )
    parts = (section.partition("\n") for section in rest)
    return {"": opening} | {heading: words for heading, _, words in parts}


def in_order(text: str, *wanted: str) -> bool:
    """Say whether the text has all of these, one after the other."""
    places = [text.find(each) for each in wanted]
    return -1 not in places and places == sorted(places)


def test_the_chat_is_ruled_out_before_the_first_step(sections: dict[str, str]) -> None:
    """Said afterwards, it comes too late."""
    assert "It never goes in the chat. Say that before they start" in sections[""]


def test_somebody_without_a_safe_computer_can_go_on(sections: dict[str, str]) -> None:
    """Nobody should borrow a stranger's computer to keep building."""
    [wait] = re.findall(r"^- \*\*A shared one.+$", sections[""], re.MULTILINE)

    assert "wait" in wait
    assert "press **Merge** themselves, and building goes on" in wait


def test_their_own_computer_has_one_way_from_start_to_end(
    sections: dict[str, str],
) -> None:
    """The name has to be exact, or the reviewer keeps waiting."""
    steps = ("claude setup-token", "copy all of it", FORM, "CLAUDE_CODE_OAUTH_TOKEN")

    assert in_order(sections[OWN], *steps, "**Add secret**")


def test_the_command_comes_first_and_stops_before_its_pull_request(
    sections: dict[str, str],
) -> None:
    """Its pull request can bring a second review, and only the token is wanted."""
    names = list(sections)
    steps = (
        "`/install-github-app`",
        "Only select repositories",
        "take the mark off the pull request review",
        "not an API key",
        "**Yes, make these changes**",
        "**Stop when GitHub offers a pull request.**",
        "CLAUDE_CODE_OAUTH_TOKEN",
    )

    assert names.index(COMMAND) < names.index(OWN)
    assert in_order(sections[COMMAND].partition("\n1. ")[2], *steps)


def test_the_command_says_what_it_leaves_behind(sections: dict[str, str]) -> None:
    """The person decides about the app, and nobody has to find the branch alone."""
    before, _, after = sections[COMMAND].partition("\n1. ")

    assert "the review doesn't need that app" in before
    assert "may read and change the code" in before
    assert "The branch it pushed stays on GitHub" in after
    assert "delete it after their yes" in after


def test_a_borrowed_computer_keeps_nothing(sections: dict[str, str]) -> None:
    """The next person at that computer finds neither a token nor a sign-in."""
    steps = (
        "private window",
        "press nothing there",
        "the only place it's saved",
        "Close the terminal window",
    )

    assert in_order(sections[BORROWED], *steps, "Sign out of GitHub and of Claude")
    assert "no note, no file, no mail to themselves and no photo" in sections[BORROWED]
    assert "`/install-github-app` isn't for here" in sections[BORROWED]


def test_a_borrowed_computer_points_at_the_right_steps(
    sections: dict[str, str],
) -> None:
    """Two lists stand above it, and only one is about a token on the screen."""
    pointed = re.findall(
        r"steps? (\d)[^.]*? of `claude setup-token`", sections[BORROWED]
    )

    assert pointed == ["1", "6"]
    assert re.search(r"^6\. .*Add secret", sections[OWN], re.MULTILINE)
    assert not re.search(r"step \d above", sections[BORROWED])


def test_a_pasted_token_is_replaced_and_never_repeated(
    sections: dict[str, str],
) -> None:
    """The answer to the person holds no token, and says what to do about it."""
    [answer] = re.findall(r"^> (.+)$", sections[LEAKED], re.MULTILINE)

    assert "don't repeat any part of it" in sections[LEAKED]
    assert in_order(answer, "still works for anyone", "Authorization tokens")
    assert in_order(answer, "take it off the list", "make a new one")
    assert "I haven't used it" in answer
    assert "doesn't switch the old one off" in sections[LEAKED]


def test_no_page_shows_what_a_token_looks_like() -> None:
    """An example is what people paste back, and what scanners take for a leak."""
    pages = [*SKILLS.glob("first-time-setup/**/*.md")]
    pages += SKILLS.glob("connect-reviewer/**/*.md")

    assert pages
    assert [page for page in pages if "sk-" in page.read_text(encoding="utf-8")] == []


def test_the_reviewer_skill_leads_here_and_has_no_second_way() -> None:
    """Two lists of the same steps would drift apart."""
    skill = (SKILLS / "connect-reviewer" / "SKILL.md").read_text(encoding="utf-8")

    assert "(../first-time-setup/references/token.md)" in skill
    assert "claude setup-token" not in skill
    assert "--try-again" in skill


def test_a_token_that_has_to_be_replaced_leads_to_the_skill() -> None:
    """Claude picks a skill by its description alone."""
    skill = (SKILLS / "connect-reviewer" / "SKILL.md").read_text(encoding="utf-8")
    [_, head, _] = skill.split("---\n", 2)

    assert re.search(
        r"^description: .*review token .* saved or replaced", head, re.MULTILINE
    )


def test_a_renewed_token_is_judged_by_its_own_review() -> None:
    """Last year's review passed with last year's token."""
    skill = (SKILLS / "connect-reviewer" / "SKILL.md").read_text(encoding="utf-8")
    [_, renewal] = skill.split("## When the token gets old\n")

    assert "remembers older reviews" in renewal
    assert "check list OWNER/REPO COMMIT" in renewal
