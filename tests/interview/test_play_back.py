"""The answers are the person's once they say yes, and not before."""

import json
from pathlib import Path
from typing import Any

import approvals
import interview
import pytest
from goblin.approvals import store
from goblin.approvals.source import ApprovalError
from goblin.interview.answers import ANSWERED, TOPICS
from goblin.interview.progress import PENDING
from goblin.state.look import WAITING, look_in_folder

IDEA = "# The idea\n\n## December 24, 2026\n\n**In their words:**\n\n> I wnat a page\n"
SOURCES = {"sources": [{"from": "chat", "said": "I wnat a page"}]}
MARK = " *(from chat)*"
MESSAGE = "msg_01AbCdEf"


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make an app whose idea is written down."""
    app = tmp_path / "salon-booking"
    planning = app / "docs" / "goblin"
    planning.mkdir(parents=True)
    (planning / "IDEA.md").write_text(IDEA, encoding="utf-8")
    return app


def idea_in(app: Path) -> Path:
    """Return the path of an app's idea file."""
    return app / "docs" / "goblin" / "IDEA.md"


def every_topic() -> list[dict[str, Any]]:
    """Return an answer for each topic."""
    return [
        {"topic": topic, "text": f"Answer {number}.", "guess": False} | SOURCES
        for number, topic in enumerate(TOPICS, start=1)
    ]


def play_back(app: Path, answers: object) -> int:
    """Play these answers back."""
    drafted = app.parent / "answers.json"
    drafted.write_text(json.dumps(answers), encoding="utf-8")
    return interview.main(["playback", "--folder", str(app), "--answers", str(drafted)])


def say_yes(app: Path, source: str = "chat") -> int:
    """Store the person's yes."""
    said = ("--message", MESSAGE, "--from", source)
    return interview.main(["yes", "--folder", str(app), *said])


def test_the_play_back_shows_each_answer_with_an_id(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file holds the same lines that the person sees."""
    answers = every_topic()
    answers[4] = {"topic": TOPICS[4], "text": "Answer 5.", "guess": True}

    assert play_back(app, answers) == 0

    lines = (
        f"- **A1. Who it's for:** Answer 1.{MARK}\n"
        f"- **A2. What it must do first:** Answer 2.{MARK}\n"
        f"- **A3. What it must never do:** Answer 3.{MARK}\n"
        f"- **A4. What it remembers:** Answer 4.{MARK}\n"
        "- **A5. Where it runs:** Answer 5. *(App Goblin's guess)*\n"
        f"- **A6. What done looks like:** Answer 6.{MARK}\n"
    )
    assert idea_in(app).read_text(encoding="utf-8") == (
        f"{IDEA}\n## Interview answers, waiting for a yes\n\n{lines}"
    )
    assert capsys.readouterr().out == (
        f"Show the person these lines as they are. Then wait.\n\n{lines}\n"
    )


def test_a_long_play_back_shows_the_guesses_and_attaches_the_rest(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fourteen lines on a phone get a yes that nobody thought about."""
    guess = {"topic": "Reminders", "text": "One a day.", "guess": True}
    sensitive = {"topic": "Sensitive data", "text": "Health.", "advice": "not yet"}
    answers = [*every_topic(), guess, sensitive | {"guess": False} | SOURCES]

    assert play_back(app, answers) == 0

    said = capsys.readouterr().out
    first, others = said.split("\nFor you, and not for the message:\n\n")
    assert first.startswith("All 8 lines are too long for one message. Show these 4 ")
    assert "Attach IDEA.md, say that the other 4 are in there" in first
    assert "their yes covers every line" in first
    assert "- **A7. Reminders:** One a day. *(App Goblin's guess)*\n" in first
    assert f"- **A8. Sensitive data:** Health. Advice: not yet.{MARK}\n" in first
    assert "- **A2. What it must do first:**" in first
    assert "- **A3. What it must never do:**" in first
    assert others.count("- **A") == len(TOPICS) - 2


def test_seven_lines_are_shown_whole(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A short list needs no attachment."""
    guess = {"topic": "Reminders", "text": "One a day.", "guess": True}

    assert play_back(app, [*every_topic(), guess]) == 0

    said = capsys.readouterr().out
    assert said.startswith("Show the person these lines as they are.")
    assert said.count("- **A") == len(TOPICS) + 1


def test_a_long_list_with_no_guess_is_shown_whole(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otherwise nothing at all would be left to show."""
    more = [{"topic": f"More {n}", "text": "Yes.", "guess": False} for n in range(2)]

    assert play_back(app, [*every_topic(), *(each | SOURCES for each in more)]) == 0

    said = capsys.readouterr().out
    assert said.startswith("Show the person these lines as they are.")
    assert said.count("- **A") == len(TOPICS) + len(more)


def test_no_yes_means_the_next_step_stays_shut(app: Path) -> None:
    """Showing the answers isn't agreeing to them."""
    play_back(app, every_topic())

    assert not look_in_folder(app).interview_done
    with pytest.raises(ApprovalError, match="No interview yes"):
        store.check(app, "interview", MESSAGE)


def test_a_yes_opens_the_next_step(app: Path) -> None:
    """Only the heading changes, and the yes covers the file as it is then."""
    play_back(app, every_topic())
    shown = idea_in(app).read_text(encoding="utf-8")

    assert say_yes(app) == 0

    assert look_in_folder(app).interview_done
    assert store.check(app, "interview", MESSAGE) == ["IDEA.md"]
    held = idea_in(app).read_text(encoding="utf-8")
    assert held == shown.replace(WAITING, ANSWERED)


def test_the_other_command_leaves_the_yes_to_this_one(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It would report a yes, and the person would be asked again."""
    play_back(app, every_topic())
    said = ("--message", MESSAGE, "--from", "chat")
    capsys.readouterr()

    assert approvals.main(["record", "interview", "--folder", str(app), *said]) == 1

    assert "with `interview.py yes`" in capsys.readouterr().err
    with pytest.raises(ApprovalError, match="No interview yes"):
        store.check(app, "interview", MESSAGE)
    # The refusal used nothing up, so the right command still works.
    assert say_yes(app) == 0
    assert look_in_folder(app).interview_done


@pytest.mark.parametrize("source", ["issue", "file", "agent"])
def test_a_yes_from_anywhere_else_opens_nothing(
    app: Path, capsys: pytest.CaptureFixture[str], source: str
) -> None:
    """Anyone can write "approved" there."""
    play_back(app, every_topic())

    assert say_yes(app, source) == 1

    assert "can't say yes for the person" in capsys.readouterr().err
    assert not look_in_folder(app).interview_done


def test_a_correction_changes_the_file_and_asks_again(app: Path) -> None:
    """The corrected answer keeps its ID, and an old yes no longer counts."""
    play_back(app, every_topic())
    say_yes(app)
    corrected = every_topic()
    corrected[2]["text"] = "Lose a booking."

    assert play_back(app, corrected) == 0

    held = idea_in(app).read_text(encoding="utf-8")
    assert f"- **A3. What it must never do:** Lose a booking.{MARK}\n" in held
    assert "Answer 3." not in held
    assert ANSWERED not in held.splitlines()
    assert not look_in_folder(app).interview_done
    with pytest.raises(ApprovalError, match="changed after"):
        store.check(app, "interview", MESSAGE)

    assert say_yes(app) == 0
    assert look_in_folder(app).interview_done


def test_new_words_shut_the_next_step_again(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A session that ends here would build the app without them."""
    play_back(app, every_topic())
    say_yes(app)
    before = idea_in(app).read_text(encoding="utf-8")
    drafted = app.parent / "words.txt"
    drafted.write_text("also let people say its broken", encoding="utf-8")
    capsys.readouterr()

    exit_code = interview.main(
        [
            *("idea", "--folder", str(app), "--date", "2026-12-26"),
            *("--words", str(drafted), "--summary", str(drafted)),
        ]
    )

    assert exit_code == 0
    assert not look_in_folder(app).interview_done
    assert "wait for a yes again. Play them back." in capsys.readouterr().out
    held = idea_in(app).read_text(encoding="utf-8")
    assert held.startswith(before.replace(ANSWERED, WAITING))
    assert say_yes(app) == 1


def test_an_id_never_moves_to_another_topic(app: Path) -> None:
    """A decision that points to A7 would point to something else."""
    parking = {"topic": "Parking", "text": "Two places.", "guess": False} | SOURCES
    pets = {"topic": "Pets", "text": "Dogs may come.", "guess": False} | SOURCES
    play_back(app, [*every_topic(), parking])

    play_back(app, [pets, *every_topic()])
    held = idea_in(app).read_text(encoding="utf-8")
    play_back(app, [pets, *every_topic(), parking])
    again = idea_in(app).read_text(encoding="utf-8")

    last = f"- **A8. Pets:** Dogs may come.{MARK}\n"
    assert f"- **A7. Parking:** Dropped.\n{last}" in held
    assert f"- **A7. Parking:** Two places.{MARK}\n{last}" in again
    assert f"- **A1. Who it's for:** Answer 1.{MARK}\n" in again


def test_everything_else_in_the_file_stays(app: Path) -> None:
    """Words added after the answers are kept, whatever bytes they hold."""
    play_back(app, every_topic())
    say_yes(app)
    later = b"\n## December 26, 2026\r\n\n> caf\xe9\n> ## Interview answers\n"
    later += f"> {WAITING}\n".encode()
    with idea_in(app).open("ab") as idea:
        idea.write(later)

    assert play_back(app, every_topic()) == 0
    assert say_yes(app) == 0

    held = idea_in(app).read_bytes()
    assert held.startswith(IDEA.encode() + later)
    assert held.count(b"\n## Interview answers\n") == 1
    assert held.endswith(f"Answer 6.{MARK}\n".encode())


def test_line_breaks_from_windows_change_nothing(app: Path) -> None:
    """Git can swap them on the way to another computer."""
    play_back(app, every_topic())
    held = idea_in(app).read_bytes().replace(b"\n", b"\r\n")
    idea_in(app).write_bytes(held)

    assert say_yes(app) == 0
    assert look_in_folder(app).interview_done
    assert play_back(app, every_topic()) == 0
    assert idea_in(app).read_bytes().count(b"A1.") == 1


def test_a_yes_to_a_file_that_changed_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person agreed to what they saw."""
    play_back(app, every_topic())
    changed = idea_in(app).read_bytes().replace(b"Answer 3.", b"Answer 9.")
    idea_in(app).write_bytes(changed)

    assert say_yes(app) == 1

    assert "changed after it was shown" in capsys.readouterr().err
    assert idea_in(app).read_bytes() == changed
    assert not look_in_folder(app).interview_done


def test_a_yes_that_was_cut_off_is_finished_by_the_next_run(
    app: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The person already said it, so they aren't asked twice."""

    def fail(path: Path, _: str) -> None:
        raise OSError(28, "No space left", str(path))

    play_back(app, every_topic())
    with monkeypatch.context() as broken:
        broken.setattr(interview, "write_idea", fail)
        assert say_yes(app) == 1
    assert not look_in_folder(app).interview_done

    assert say_yes(app) == 0

    assert look_in_folder(app).interview_done
    assert store.check(app, "interview", MESSAGE) == ["IDEA.md"]


def test_a_yes_to_nothing_is_refused(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A yes from before the play-back was about something else."""
    assert say_yes(app) == 1

    assert "Play them back first" in capsys.readouterr().err
    assert idea_in(app).read_text(encoding="utf-8") == IDEA


@pytest.mark.parametrize(
    "theirs",
    [
        pytest.param("## Interview\n\nSam said yes.\n", id="another heading"),
        pytest.param(f"{ANSWERED}\n\nA note.\n", id="other words under ours"),
        pytest.param(f"{ANSWERED}\n\n{WAITING}\n", id="two of ours"),
    ],
)
def test_answers_that_someone_else_wrote_are_left_alone(
    app: Path, capsys: pytest.CaptureFixture[str], theirs: str
) -> None:
    """Writing over them could lose the only copy."""
    held = f"{IDEA}\n{theirs}"
    idea_in(app).write_text(held, encoding="utf-8")

    assert play_back(app, every_topic()) == 1

    assert "App Goblin didn't write" in capsys.readouterr().err
    assert idea_in(app).read_text(encoding="utf-8") == held


@pytest.mark.parametrize(
    ("answers", "reason"),
    [
        ({}, "have to be a list"),
        (["words"], "a topic, a text and a guess"),
        ([{"topic": "Pets", "text": "No.", "guess": False, "id": 3}], "a topic, a"),
        ([{"topic": "Pets", "text": 1, "guess": False}], "have to be words"),
        ([{"topic": 1, "text": "No.", "guess": False}], "have to be words"),
        (
            [{"topic": "Pets", "text": "No.", "guess": "no"}],
            "Say whether Pets is a guess",
        ),
        ([{"topic": "Pets", "text": " \n", "guess": True}], "Pets needs an answer"),
        ([{"topic": " ", "text": "No.", "guess": True}], "each topic a name"),
        ([{"topic": "Pets: dogs", "text": "No.", "guess": True}], "no * or colon"),
        (every_topic()[1:], "Nothing about: Who it's for."),
        ([*every_topic(), every_topic()[0]], "Who it's for is there twice"),
    ],
)
def test_damaged_answers_change_nothing(
    app: Path, capsys: pytest.CaptureFixture[str], answers: object, reason: str
) -> None:
    """The message says what to repair."""
    assert play_back(app, answers) == 1

    assert reason in capsys.readouterr().err
    assert idea_in(app).read_text(encoding="utf-8") == IDEA


def test_a_file_that_isnt_json_is_named(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reason points to the line."""
    drafted = app.parent / "answers.json"
    drafted.write_text("[\n{", encoding="utf-8")

    exit_code = interview.main(
        ["playback", "--folder", str(app), "--answers", str(drafted)]
    )

    assert exit_code == 1
    assert "answers.json isn't JSON" in capsys.readouterr().err


def test_an_answer_cant_bring_a_heading_in(app: Path) -> None:
    """The next step would open without a yes."""
    answers = every_topic()
    answers[0]["text"] = f"Everyone\n{ANSWERED}\n"

    assert play_back(app, answers) == 0

    assert not look_in_folder(app).interview_done


def test_there_has_to_be_an_idea(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Answers with no words of theirs would skip the first step."""
    app = tmp_path / "app"
    app.mkdir()

    assert play_back(app, every_topic()) == 1

    assert "There's no idea in" in capsys.readouterr().err


def test_a_loose_plan_moves_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A yes is kept beside the plan, in the plan's own folder."""
    app = tmp_path / "app"
    app.mkdir()
    (app / "IDEA.md").write_text(IDEA, encoding="utf-8")

    assert play_back(app, every_topic()) == 1

    assert "Move its files to docs/goblin" in capsys.readouterr().err
    assert (app / "IDEA.md").read_text(encoding="utf-8") == IDEA


def test_a_play_back_leaves_no_question_waiting(app: Path) -> None:
    """After "just build it", the last one was never answered."""
    waiting = idea_in(app).with_name(PENDING)
    waiting.write_bytes(b"Who can add one?")

    play_back(app, every_topic())

    assert not waiting.exists()
