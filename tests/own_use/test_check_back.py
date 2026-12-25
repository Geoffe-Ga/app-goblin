"""On a day the person picked, they get their own words back and one question."""

import json
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import check_back
import pytest
import where_was_i

from tests.github.fake import Answer, FakeGitHub, running
from tests.state.apps import FOLDER, put_file_on_github, put_on_github

LAUNCH, PICKED = "2026-12-25", "2027-03-25"
WORTH = "Ten people booked without calling me.\nAnd I'd use it myself."
IN_CHAT = ("--message", "msg_01AbCdEf", "--from", "chat")
HELD = "docs/goblin/check_back.json"

Run = Callable[..., str]


@pytest.fixture(name="app")
def make_app(tmp_path: Path) -> Path:
    """Make a clone of an app with a plan."""
    app = tmp_path / "salon"
    (app / "docs/goblin").mkdir(parents=True)
    return app


@pytest.fixture(name="run")
def make_run(app: Path, capsys: pytest.CaptureFixture[str]) -> Run:
    """Return a way to run the script the way the skill does."""

    def run(*given: str, today: str = LAUNCH, code: int = 0) -> str:
        """Return what it said."""
        options = [*given, "--folder", str(app), "--today", today]
        assert check_back.main(options) == code
        said = capsys.readouterr()
        return (said.err if code == 1 else said.out).strip()

    return run


@pytest.fixture(name="save")
def make_save(run: Run, tmp_path: Path) -> Run:
    """Return a way to save what the person wrote, and a day."""

    def save(on: str = PICKED, worth: str = WORTH, **more: Any) -> str:
        """Return what the script said."""
        words = tmp_path / "worth.txt"
        words.write_text(worth, encoding="utf-8")
        given = ("save", "--on", on, "--worth-file", str(words))
        return run(*given, *more.pop("source", IN_CHAT), **more)

    return save


def held(app: Path) -> Any:
    """Return everything that was kept."""
    return json.loads((app / HELD).read_text(encoding="utf-8"))["asks"]


def test_the_question_comes_on_its_day_with_their_words(run: Run, save: Run) -> None:
    """Nobody else's idea of success gets in between."""
    assert save() == (
        "Wrote check_back.json. Send it in a pull request, and set a reminder for "
        "2027-03-25."
    )

    early = run("ask", today="2027-03-24", code=3)
    question = run("ask", today=PICKED)

    assert early == "The day they picked is 2027-03-25."
    assert question == (
        "On 2026-12-25 you wrote down what would make your app worth more of your "
        "time:\n\n"
        "> Ten people booked without calling me.\n> And I'd use it myself.\n\n"
        "Today is the day you picked to look back. Should we keep going, leave it as "
        "it is, or shut it down?"
    )


def test_a_day_that_was_missed_still_counts(run: Run, save: Run) -> None:
    """Somebody can be away for a month."""
    save()

    assert "You picked 2027-03-25 to look back, and that has passed." in run(
        "ask", today="2027-04-30"
    )


@pytest.mark.parametrize(
    "choice, words",
    [
        ("keep-going", "plan it from the decision sheet on"),
        ("leave-it", "Build nothing new"),
        ("shut-it-down", "Pause the app"),
    ],
)
def test_the_answer_is_kept_with_its_date(
    app: Path, run: Run, save: Run, choice: str, words: str
) -> None:
    """Later, they can see what they decided, when, and by which words."""
    save()

    said = run("answer", choice, *IN_CHAT, today="2027-03-26")

    assert said.startswith("Wrote check_back.json. ")
    assert words in said
    assert held(app) == [
        {
            "on": PICKED,
            "worth": WORTH,
            "written": LAUNCH,
            "message": "msg_01AbCdEf",
            "answer": {
                "choice": choice,
                "on": "2027-03-26",
                "message": "msg_01AbCdEf",
            },
        }
    ]
    assert run("ask", today="2027-03-26", code=1) == (
        "Nobody has picked a day to look back."
    )


def test_a_new_day_comes_after_an_answer(app: Path, run: Run, save: Run) -> None:
    """Before the answer it replaces the old one, because they changed their mind."""
    assert "replaces" not in save()
    said = save(on="2027-02-01", worth="Five bookings.")
    assert "It replaces 2027-03-25 and their words then." in said
    assert [each["on"] for each in held(app)] == ["2027-02-01"]

    run("answer", "keep-going", *IN_CHAT, today="2027-02-01")
    assert "replaces" not in save(on="2027-08-01", today="2027-02-01")

    assert [each["on"] for each in held(app)] == ["2027-02-01", "2027-08-01"]
    assert held(app)[0]["answer"]["choice"] == "keep-going"
    assert "> Ten people" in run("ask", today="2027-08-01")


@pytest.mark.parametrize(
    "given, problem",
    [
        ({"on": LAUNCH}, "2026-12-25 isn't after today"),
        ({"worth": " \n"}, "in their words"),
        (
            {"source": ("--message", "msg_1", "--from", "agent")},
            "Another agent can't say yes for the person",
        ),
    ],
)
def test_some_days_arent_kept(
    app: Path, save: Run, given: dict[str, Any], problem: str
) -> None:
    """A day that has passed would never come, and the words have to be theirs."""
    assert problem in save(code=1, **given)
    assert not (app / HELD).exists()


def test_they_can_decide_before_the_day(app: Path, run: Run, save: Run) -> None:
    """Somebody who knows already doesn't have to wait."""
    save()

    run("answer", "leave-it", *IN_CHAT, today="2027-01-10")

    assert held(app)[0]["answer"]["on"] == "2027-01-10"


def test_a_write_that_fails_leaves_nothing_behind(app: Path, save: Run) -> None:
    """A stray file would end up in the pull request."""
    (app / HELD).mkdir()
    (app / HELD / "x").touch()

    save(code=1)

    assert [path.name for path in (app / HELD).parent.iterdir()] == ["check_back.json"]


def test_only_the_person_answers(app: Path, run: Run, save: Run) -> None:
    """A page that says to shut the app down decides nothing."""
    save()

    problem = run("answer", "shut-it-down", "--message", "m1", "--from", "page", code=1)

    assert "A page can't say yes for the person" in problem
    assert held(app)[0]["answer"] is None


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        '{"asks": 1}',
        '{"asks": [1]}',
        '{"asks": [{"on": "soon"}]}',
        '{"asks": [{"on": "2027-03-25"}]}',
        '{"asks": [{"on": "2027-03-25", "worth": 1, "written": "x", "message": "m", '
        '"answer": null}]}',
    ],
)
def test_a_damaged_file_isnt_the_same_as_none(app: Path, run: Run, text: str) -> None:
    """Their words may still be there in git."""
    (app / HELD).write_text(text, encoding="utf-8")

    assert run("ask", code=1) == (
        "check_back.json is damaged. Put back its last good version from git."
    )


def test_an_app_without_a_plan_has_no_place_for_it(app: Path, save: Run) -> None:
    """The folder that was named may be the wrong one."""
    (app / "docs/goblin").rmdir()

    assert "There's no docs/goblin in" in save(code=1)


def test_a_day_has_one_way_to_be_written(capsys: pytest.CaptureFixture[str]) -> None:
    """3/4 is in March for some and in April for others."""
    with pytest.raises(SystemExit) as stopped:
        check_back.main(["ask", "--folder", ".", "--today", "3/4/2027"])

    assert stopped.value.code == 2
    assert "write the day like 2027-03-25" in capsys.readouterr().err


@pytest.fixture(name="fake")
def app_on_github(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    """Pretend that a launched app is on GitHub, and that no day was picked."""
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.setenv(name, "*")
    monkeypatch.setenv("GH_TOKEN", "not-a-real-key")
    with running() as fake:
        put_on_github(fake, {"IDEA.md": "x", "LAUNCH.md": "x"})
        yield fake


def resume(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str], today: str
) -> str | None:
    """Come back to the app, and return the note that's passed on."""
    given = ["--repo", "o/r"]
    assert where_was_i.main(given, fake.url, date.fromisoformat(today)) == 0
    note: str | None = json.loads(capsys.readouterr().out)["note"]
    return note


def test_coming_back_brings_it_up_once_the_day_is_there(
    app: Path, fake: FakeGitHub, save: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    """A reminder can get lost, so whoever asks where they were hears of it too."""
    assert resume(fake, capsys, PICKED) is None
    save()
    text = (app / HELD).read_text(encoding="utf-8")
    put_file_on_github(fake, "check_back.json", text)

    assert resume(fake, capsys, "2027-03-24") is None
    note = resume(fake, capsys, PICKED)
    assert note and note.startswith("2027-03-25 was the day that the person picked")

    put_file_on_github(fake, "check_back.json", text.replace("null", "true"))
    assert resume(fake, capsys, PICKED) is None
    put_file_on_github(fake, "check_back.json", "{")
    assert "is damaged" in str(resume(fake, capsys, PICKED))


def test_trouble_at_github_isnt_read_as_no_day(
    fake: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person would never hear that their day has come."""
    fake.on("GET", f"{FOLDER}/check_back.json", Answer(502, {"message": "Later"}))

    assert where_was_i.main(["--repo", "o/r"], fake.url, date(2027, 3, 25)) == 1
    assert "Later" in capsys.readouterr().err
