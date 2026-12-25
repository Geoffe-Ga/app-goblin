"""The person hears what GitHub won't do for them, and which ways are left."""

import json
from typing import Any

import merge_gate
import pytest
from goblin.gate.protection import (
    CHOICES,
    ENFORCED,
    NOT_ON_THIS_PLAN,
    TURNED_OFF,
    look_at_protection,
)
from goblin.github.client import Client

from tests.gate.pull import set_pull
from tests.github.fake import Answer, FakeGitHub

RULES = "/repos/o/r/rules/branches/release%2Fnext"
BRANCH = "/repos/o/r/branches/release%2Fnext"
# GitHub's own words, from two public reports about private repos on a free plan. Both
# were read on 25 December 2026. App Goblin has no such repo to ask about itself.
# - A person's repo, asked for its rulesets, 25 September 2026:
#   https://github.com/cbusillo/codex-skills/issues/801
# - An organization's repo, asked for the rules of its main branch, which is the
#   question the gate asks, 15 December 2026:
#   https://github.com/NousResearch/hermes-agent/issues/170294
UPGRADE = "Upgrade to GitHub Pro or make this repository public to enable this feature."


def set_branch(fake: FakeGitHub, rules: Answer, contexts: list[str]) -> Client:
    """Answer with these rules, and these checks from the older protection."""
    fake.on("GET", "/repos/o/r", Answer(body={"default_branch": "release/next"}))
    fake.on("GET", RULES, rules)
    older = {"required_status_checks": {"contexts": contexts}}
    fake.on("GET", BRANCH, Answer(body={"protection": older}))
    return Client("not-a-real-key", fake.url)


def test_a_free_private_repo_gets_three_ways_on(fake: FakeGitHub) -> None:
    """Public, paid, or a person who presses Merge."""
    client = set_branch(fake, Answer(403, {"message": UPGRADE}), [])

    answer = look_at_protection(client, "o/r")

    assert answer == {
        "enforced": False,
        "about": NOT_ON_THIS_PLAN,
        "choices": list(CHOICES),
    }
    for choice, word in zip(CHOICES, ("public", "Pay", "press Merge"), strict=True):
        assert word in choice


@pytest.mark.parametrize(
    "rules, contexts",
    [([{"type": "required_status_checks"}], []), ([], ["Tests"])],
    ids=["a rule", "the older way"],
)
def test_checks_that_github_insists_on_are_enforced(
    fake: FakeGitHub, rules: list[Any], contexts: list[str]
) -> None:
    """Either way of protecting a branch counts."""
    client = set_branch(fake, Answer(body=rules), contexts)

    answer = look_at_protection(client, "o/r")

    assert answer == {"enforced": True, "about": ENFORCED, "choices": []}


def test_protection_without_checks_is_not_enough(fake: FakeGitHub) -> None:
    """A rule against deleting the branch lets a red pull request merge."""
    client = set_branch(fake, Answer(body=[{"type": "deletion"}]), [])

    answer = look_at_protection(client, "o/r")

    assert answer == {
        "enforced": False,
        "about": TURNED_OFF.format("o/r"),
        "choices": [],
    }


def test_no_right_to_ask_is_not_a_missing_plan(fake: FakeGitHub) -> None:
    """Nobody should pay because a key is weak."""
    refusal = Answer(403, {"message": "Resource not accessible by integration"})

    answer = look_at_protection(set_branch(fake, refusal, []), "o/r")

    assert answer["enforced"] is None
    assert "Resource not accessible" in answer["about"]
    assert answer["choices"] == []


@pytest.mark.parametrize("rules", [[{}], ["a word"], [None]])
def test_an_answer_it_cannot_read_is_only_reported(
    fake: FakeGitHub, rules: list[Any]
) -> None:
    """Advice can't bring the whole gate down."""
    answer = look_at_protection(set_branch(fake, Answer(body=rules), []), "o/r")

    assert answer["enforced"] is None
    assert "no type in it" in answer["about"]


def test_the_script_says_it_beside_the_six_rules(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """It's advice, so it has no part in the answer about this pull request."""
    set_branch(fake, Answer(403, {"message": UPGRADE}), [])

    merge_gate.main(["o/r", "12"], api=set_pull(fake).api)

    answer = json.loads(capsys.readouterr().out)
    assert answer["github"]["choices"] == list(CHOICES)
    assert len(answer["rules"]) == 6
