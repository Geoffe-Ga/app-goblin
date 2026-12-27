"""The person hears about Railway's bill before it surprises them, or says no."""

from pathlib import Path

import deploy
import pytest
from goblin.deploy.budget import Budget, BudgetError, read
from goblin.deploy.record import change_live, read_live
from goblin.deploy.site import Answer

ANSWER = ["--message", "2026-12-25T10:00", "--from", "chat"]


@pytest.fixture(name="planned")
def app_with_a_plan(tmp_path: Path) -> Path:
    """Return an app with a planning folder."""
    (tmp_path / "docs/goblin").mkdir(parents=True)
    return tmp_path


def test_setup_isnt_finished_without_an_answer(
    planned: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The app is fine, and the person still has to hear about the bill."""
    answers = {
        ("GET", "/health"): Answer(200),
        ("GET", "/"): Answer(200, "Test version."),
        ("POST", "/sign-up"): Answer(403),
    }
    monkeypatch.setattr(deploy, "open_site", lambda _: lambda *wanted: answers[wanted])
    live = ["live", str(planned), "--address", "https://salon.up.railway.app"]

    assert deploy.main(live) == 1
    assert "no answer about the bill yet" in capsys.readouterr().err

    assert deploy.main(["budget", str(planned), "--no-alert", *ANSWER]) == 0
    assert deploy.main(live) == 0


def test_says_what_the_hard_limit_does_before_they_choose(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An app that goes offline by surprise is worse than a bill."""
    assert deploy.main(["budget", str(planned)]) == 1

    said = " ".join(capsys.readouterr().err.split())
    assert "takes everything in that workspace offline until you raise it" in said
    assert "a hard limit there, of $10 or more" in said
    assert "can't be set for this app alone" in said
    assert '"No alert" is fine too.' in said


@pytest.mark.parametrize(
    ("chosen", "budget", "said"),
    [
        (["--alert", "5"], Budget(5), ["Railway emails them at $5."]),
        (
            ["--alert", "5", "--hard-limit", "20"],
            Budget(5, 20),
            [
                "Railway emails them at $5.",
                "Everything in the workspace goes offline at $20.",
            ],
        ),
        (["--no-alert"], Budget(None), ["They don't want an email about the bill."]),
        (
            ["--no-alert", "--hard-limit", "10"],
            Budget(None, 10),
            [
                "They don't want an email about the bill.",
                "Everything in the workspace goes offline at $10.",
            ],
        ),
    ],
)
def test_keeps_their_answer_and_the_message_it_came_from(
    planned: Path,
    capsys: pytest.CaptureFixture[str],
    chosen: list[str],
    budget: Budget,
    said: list[str],
) -> None:
    """The launch reads it again."""
    assert deploy.main(["budget", str(planned), *chosen, *ANSWER]) == 0

    assert capsys.readouterr().out.splitlines() == said
    assert read(planned) == budget
    assert read_live(planned)["budget"]["message"] == "chat:2026-12-25T10:00"
    assert deploy.main(["budget", str(planned)]) == 0


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        (["--alert", "0", *ANSWER], "above zero"),
        (["--alert", "5", "--hard-limit", "-1", *ANSWER], "above zero"),
        (["--alert", "5", "--hard-limit", "9", *ANSWER], "no hard limit under $10"),
        (["--alert", "20", "--hard-limit", "20", *ANSWER], "go offline at $20, before"),
        (["--alert", "5"], "Name their answer with --message"),
        (["--alert", "5", "--message", "12"], "where you read it with --from"),
        (["--no-alert", "--message", "12", "--from", "page"], "A page can't say yes"),
        (["--hard-limit", "20", *ANSWER], "with --alert or --no-alert"),
    ],
)
def test_keeps_no_answer_that_cant_be_right(
    planned: Path,
    capsys: pytest.CaptureFixture[str],
    options: list[str],
    reason: str,
) -> None:
    """Only the person can say no to an alert, and only in chat."""
    assert deploy.main(["budget", str(planned), *options]) == 1

    assert reason in capsys.readouterr().err
    assert not read_live(planned)


@pytest.mark.parametrize("held", ["yes", {"alert": "5"}, {"alert": True}])
def test_a_damaged_answer_is_asked_for_again(planned: Path, held: object) -> None:
    """Anyone who can change the repo can edit the record."""
    change_live(planned, budget=held)

    with pytest.raises(BudgetError, match="Ask again"):
        read(planned)
