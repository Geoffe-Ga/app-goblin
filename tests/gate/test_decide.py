"""Only six times yes is safe, and every answer comes with its reason."""

import json
from typing import Any

import merge_gate
import pytest
from goblin.gate import decide as gate
from goblin.gate.parts import NO, NOT_CHECKED, YES, Answer, PullRequest, Rule
from goblin.github.client import Client, GitHubError

from tests.github.fake import Answer as Reply
from tests.github.fake import FakeGitHub

COMMIT = "ab" * 20
PULL = "/repos/o/r/pulls/12"


@pytest.fixture(name="client")
def client_for(fake: FakeGitHub) -> Client:
    """Reach a pretend GitHub that has pull request 12."""
    fake.on("GET", PULL, Reply(body={"head": {"sha": COMMIT}}))
    return Client("not-a-real-key", fake.url)


def saying(word: str) -> Rule:
    """Make a rule that always gives this answer."""
    return lambda _client, _pull: Answer(word, f"because {word}")


def answers_of(answer: dict[str, Any]) -> list[str]:
    """Return what each rule said, in order."""
    return [rule["answer"] for rule in answer["rules"]]


def test_the_script_names_all_six_rules_and_the_commit(
    client: Client, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whoever reads the answer sees every rule, whatever each one says."""
    code = merge_gate.main(["o/r", "12"], api=client.api)

    answer = json.loads(capsys.readouterr().out)
    assert code == merge_gate.NOT_SAFE
    assert answer["safe"] is False
    assert (answer["repo"], answer["pull_request"]) == ("o/r", 12)
    assert answer["commit"] == COMMIT
    assert [rule["rule"] for rule in answer["rules"]] == [1, 2, 3, 4, 5, 6]
    assert all(rule["about"] and rule["reason"] for rule in answer["rules"])
    assert {request.method for request in fake.received} == {"GET"}


def test_a_rule_that_is_not_built_is_not_checked(client: Client) -> None:
    """A gap in the gate stops a merge, and says that it's a gap."""
    pull = PullRequest("o/r", 12, COMMIT)

    assert gate.not_built(client, pull) == Answer(NOT_CHECKED, gate.NOT_BUILT)


def test_six_times_yes_is_safe(client: Client) -> None:
    """Nothing else is."""
    answer = gate.decide(client, "o/r", 12, [("A rule.", saying(YES))] * 6)

    assert answer["safe"] is True
    assert answer["rules"][5] == {
        "rule": 6,
        "about": "A rule.",
        "answer": "yes",
        "reason": "because yes",
    }


@pytest.mark.parametrize("word", [NO, NOT_CHECKED, "", "YES", "a word added later"])
@pytest.mark.parametrize("place", range(6))
def test_one_other_answer_is_not_safe(client: Client, word: str, place: int) -> None:
    """Any unknown answer is a no, whichever rule gives it."""
    rules = [("A rule.", saying(YES))] * 6
    rules[place] = ("The odd one.", saying(word))

    answer = gate.decide(client, "o/r", 12, rules)

    assert answer["safe"] is False
    assert answers_of(answer)[place] == word


def test_a_rule_that_cannot_find_out_does_not_hide_the_others(client: Client) -> None:
    """GitHub failing in the middle leaves one rule open and six answers."""

    def fails(_client: Client, _pull: PullRequest) -> Answer:
        raise GitHubError(502, "Bad Gateway")

    rules = [("Fails.", fails), *[("A rule.", saying(YES))] * 5]
    answer = gate.decide(client, "o/r", 12, rules)

    assert answer["safe"] is False
    assert answers_of(answer) == [NOT_CHECKED, YES, YES, YES, YES, YES]
    assert answer["rules"][0]["reason"] == "GitHub answered 502: Bad Gateway"


def test_each_rule_is_asked_about_the_same_commit(client: Client) -> None:
    """A push while the gate is thinking can't mix two commits in one answer."""
    asked: list[PullRequest] = []

    def remembers(_client: Client, pull: PullRequest) -> Answer:
        asked.append(pull)
        return Answer(YES, "seen")

    gate.decide(client, "o/r", 12, [("A rule.", remembers)] * 6)

    assert asked == [PullRequest("o/r", 12, COMMIT)] * 6


def test_the_script_succeeds_only_when_it_is_safe(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """So a script that chains commands can't merge on a no."""
    monkeypatch.setattr(merge_gate, "decide", lambda *_: {"safe": True})

    assert merge_gate.main(["o/r", "12"], api=client.api) == merge_gate.SAFE


def test_a_missing_pull_request_gets_no_answer(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The repo is there, so the message is about the number."""
    facts = {"full_name": "o/r", "default_branch": "main", "private": False}
    fake.on("GET", "/repos/o/r", Reply(body=facts))

    code = merge_gate.main(["o/r", "12"], api=fake.url)

    captured = capsys.readouterr()
    assert (code, captured.out) == (1, "")
    assert captured.err == "GitHub answered 404: Not Found\n"


def test_a_repo_out_of_reach_is_named(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """GitHub answers a hidden repo and a missing one alike."""
    code = merge_gate.main(["o/r", "12"], api=fake.url)

    captured = capsys.readouterr()
    assert (code, captured.out) == (3, "")
    assert captured.err.startswith("Can't reach o/r:")


@pytest.mark.parametrize("found", [{}, {"head": None}, {"head": {}}, []])
def test_an_answer_without_a_commit_is_refused(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], found: Any
) -> None:
    """There's nothing to judge without one exact commit."""
    fake.on("GET", PULL, Reply(body=found))

    assert merge_gate.main(["o/r", "12"], api=fake.url) == 1
    assert capsys.readouterr().out == ""


def test_no_key_is_said_before_anything_is_asked(
    fake: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The person learns what to set."""
    monkeypatch.delenv("GH_TOKEN")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    assert merge_gate.main(["o/r", "12"], api=fake.url) == 1
    assert "Set GH_TOKEN" in capsys.readouterr().err
    assert not fake.received


@pytest.mark.parametrize("words", [["o/r", "0"], ["o/r", "x"], ["../r", "12"], ["o/r"]])
def test_a_wrong_command_asks_nothing(fake: FakeGitHub, words: list[str]) -> None:
    """A name or a number can't become another address."""
    with pytest.raises(SystemExit) as stopped:
        merge_gate.main(words, api=fake.url)

    assert stopped.value.code == 2
    assert not fake.received
