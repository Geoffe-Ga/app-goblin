"""A first pull request gets merged by the person, with no token anywhere."""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import repo_setup
from goblin.github import checks

from tests.github.fake import running
from tests.repo_setup.conftest import Repo

SKILLS = Path(__file__).parents[2] / "plugin" / "skills"
PAGE = SKILLS / "first-time-setup" / "references" / "first-pull-request.md"
LONGEST_SUMMARY = 100


@pytest.fixture(name="repo")
def repo_without_a_token(monkeypatch: pytest.MonkeyPatch) -> Iterator[Repo]:
    """Make a new repo on a pretend GitHub, with no review token within reach."""
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.setenv(name, "*")
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    with running() as fake:
        yield Repo(fake)


@pytest.fixture(name="page")
def read_page() -> str:
    """Return the page on asking for the merge."""
    return PAGE.read_text(encoding="utf-8")


def test_no_step_up_to_the_first_merge_asks_for_a_token(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reviewer comes after it, so somebody with only a phone gets this far."""
    told = []
    for finish in (repo.add_starter, repo.pass_checks, repo.merge_first_pull):
        assert repo_setup.main(["next", "--repo", "o/r"], api=repo.fake.url) == 0
        told.append(json.loads(capsys.readouterr().out))
        finish()

    assert [each["step"] for each in told] == [
        "Starter",
        "Checks",
        "First pull request",
    ]
    assert "token" not in json.dumps(told).lower()
    assert [each.path for each in repo.fake.received if "secrets" in each.path] == []


def test_every_state_of_the_checks_says_what_to_do(page: str) -> None:
    """Waiting for green is a trap when nothing runs."""
    states = (checks.PASSED, checks.FAILED, checks.PENDING, checks.NONE)

    assert re.findall(r"^- \*\*`(\w+)`:\*\*", page, re.MULTILINE) == list(states)


def test_a_review_that_waits_for_a_token_holds_nothing_up(page: str) -> None:
    """It stays pending until there's a token, and somebody may never have one."""
    [pending] = re.findall(r"^- \*\*`pending`:\*\* (.+)$", page, re.MULTILINE)

    assert "`Claude review` stays pending" in pending
    assert "If that's the only one left, go on" in pending


def test_the_example_is_one_plain_paragraph(page: str) -> None:
    """A newcomer decides by it, so it names what nobody checked and the way back."""
    [summary] = re.findall(r"^> (.+)$", page, re.MULTILINE)

    assert len(summary.split()) <= LONGEST_SUMMARY
    assert "tests" in summary
    assert "No other person or reviewer has read it" in summary
    assert "take it out again" in summary


def test_they_hear_what_to_see_press_and_expect(page: str) -> None:
    """The step has the same three parts as the ones on the GitHub page."""
    section = page.split("## Tell them where to press\n")[1].split("\n## ")[0]

    parts = re.findall(r"^- \*\*([^*]+):\*\* \S", section, re.MULTILINE)
    assert parts == ["What they'll see", "What to press", "How you check it"]
    assert "**Merge pull request**, and then **Confirm merge**" in section


@pytest.mark.parametrize("skill", ["first-time-setup", "repo-setup"])
def test_both_ways_here_lead_to_the_page(skill: str) -> None:
    """One asks for the merge of a new app's change, and one of any other."""
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")

    assert "references/first-pull-request.md)" in text
