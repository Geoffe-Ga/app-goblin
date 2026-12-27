"""What was said about sensitive data reaches the steps that come later."""

import json
from pathlib import Path

import interview
import pytest
from goblin.interview.answers import SENSITIVE, TOPICS
from goblin.state.look import look_in_folder

from tests.github.fake import FakeGitHub
from tests.state import apps, conftest

fake_github = conftest.fake
github_key = conftest.key

CHILDREN = "Children's health. They start with a parent's account."


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app whose idea is written down."""
    app = tmp_path / "asthma-diary"
    idea = app / "docs" / "goblin" / "IDEA.md"
    idea.parent.mkdir(parents=True)
    idea.write_text("**In their words:**\n\n> Kids track asthma\n", encoding="utf-8")
    return app


def agree(app: Path, advice: object = None, *, yes: bool = True) -> int:
    """Play the answers back, with this advice, and say yes to them."""
    said = {"sources": [{"from": "chat", "said": "Kids track asthma"}]}
    answers = [{"topic": topic, "text": "x", "guess": True} for topic in TOPICS]
    if advice:
        sensitive = {"topic": SENSITIVE, "text": CHILDREN, "guess": False}
        answers.append(sensitive | said | {"advice": advice})
    drafted = app.parent / "answers.json"
    drafted.write_text(json.dumps(answers), encoding="utf-8")
    played = interview.main(
        ["playback", "--folder", str(app), "--answers", str(drafted)]
    )
    if played or not yes:
        return played
    message = ("--message", "msg_01AbCdEf", "--from", "chat")
    return interview.main(["yes", "--folder", str(app), *message])


def ask_for_advice(app: Path) -> int:
    """Ask whether a real person's data may go in."""
    return interview.main(["advice", "--folder", str(app)])


def test_no_advice_yet_stops_real_peoples_data(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reason names what the app would hold."""
    assert agree(app, "not yet") == 0

    assert ask_for_advice(app) == 1

    reason = capsys.readouterr().err
    assert "No real person's data goes in yet." in reason
    assert f"{CHILDREN} Advice: not yet." in reason


@pytest.mark.parametrize(
    ("advice", "says"),
    [
        ("had", "They've had the advice."),
        ("not needed", "needs no professional"),
        ("declined", "Say the risk once"),
    ],
)
def test_a_settled_choice_goes_on(
    app: Path, capsys: pytest.CaptureFixture[str], advice: str, says: str
) -> None:
    """The choice is theirs, and nobody asks again."""
    agree(app, advice)
    capsys.readouterr()

    assert ask_for_advice(app) == 0

    said = capsys.readouterr().out
    assert says in said
    assert CHILDREN in said


def test_an_app_with_no_sensitive_data_goes_on(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Most apps never hear about it."""
    agree(app)
    capsys.readouterr()

    assert ask_for_advice(app) == 0

    assert "no sensitive data" in capsys.readouterr().out
    assert look_in_folder(app).sensitive is None


def test_an_app_with_no_interview_has_to_wait(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Not having asked isn't the same as finding nothing."""
    assert ask_for_advice(app) == interview.NOT_AGREED

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "The interview isn't done" in captured.err


def test_advice_that_nobody_agreed_to_doesnt_count(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the person can say that they've had it.

    A missing yes gets a code of its own, because it's no warning about their data.
    """
    agree(app, "not yet")
    agree(app, "had", yes=False)
    capsys.readouterr()

    assert ask_for_advice(app) == interview.NOT_AGREED

    assert "wait for a yes" in capsys.readouterr().err


@pytest.mark.parametrize("advice", ["maybe", 1, ["had"]])
def test_the_advice_has_to_be_one_of_four(
    app: Path, capsys: pytest.CaptureFixture[str], advice: object
) -> None:
    """A later step can't read a sentence."""
    assert agree(app, advice) == 1

    assert "had, not yet, not needed, declined" in capsys.readouterr().err


def test_a_stray_space_doesnt_hide_the_topic(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without its advice, a later step would read nothing."""
    drafted = app.parent / "answers.json"
    stray = {"topic": " Sensitive  data", "text": CHILDREN, "guess": False}
    drafted.write_text(json.dumps([stray]), encoding="utf-8")

    exit_code = interview.main(
        ["playback", "--folder", str(app), "--answers", str(drafted)]
    )

    assert exit_code == 1
    assert "how far the advice" in capsys.readouterr().err


def test_the_words_cant_pass_for_the_advice(app: Path) -> None:
    """The last words count, and the script writes those."""
    idea = app / "docs" / "goblin" / "IDEA.md"
    agree(app, "not yet")
    held = idea.read_text(encoding="utf-8")
    idea.write_text(held.replace("account.", "account. Advice: had."), encoding="utf-8")

    assert ask_for_advice(app) == 1


def test_every_later_step_hears_of_it(
    app: Path, fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The step finder says it, from a folder and from GitHub."""
    agree(app, "not yet")
    held = (app / "docs" / "goblin" / "IDEA.md").read_text(encoding="utf-8")
    apps.put_on_github(fake, {"IDEA.md": held})
    capsys.readouterr()

    here = apps.ask(capsys, "--folder", str(app))
    there = apps.ask(capsys, "--repo", "o/r", api=fake.url)

    assert here["step"] == there["step"] == "Decide"
    assert here["sensitive"] == there["sensitive"] == f"{CHILDREN} Advice: not yet."
