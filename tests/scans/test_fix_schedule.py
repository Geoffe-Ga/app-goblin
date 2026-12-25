"""The person says once how often to fix things, and that holds from then on."""

import json
from datetime import date
from pathlib import Path

import fix_schedule
import pytest
from check_recommendation import find_problems
from goblin.scans.schedule import DEFAULT, FILE, QUESTION, Schedule

FRIDAY = date(2027, 1, 8)
ANSWER = ("--message", "msg_01AbCdEf", "--from", "chat")


@pytest.fixture(name="planned")
def app_with_a_plan(tmp_path: Path) -> Path:
    """Return an app that has a folder for its plan."""
    (tmp_path / "docs" / "goblin").mkdir(parents=True)
    return tmp_path


def run(
    app: Path,
    capsys: pytest.CaptureFixture[str],
    *command: str,
    today: date = FRIDAY,
) -> str:
    """Run a command that should work, and return what it said."""
    code = fix_schedule.main([*command, "--folder", str(app)], today)
    said = capsys.readouterr()
    assert (code, said.err) == (0, "")
    return said.out.strip()


def test_the_answer_is_saved_and_not_asked_again(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The first time brings the question, and every later time the answer."""
    rule = "Serious holes right away, and everything else every other Tuesday."
    assert run(planned, capsys, "ask") == QUESTION.strip()

    assert run(planned, capsys, "save", *ANSWER) == f"Saved. {rule}"

    assert run(planned, capsys, "ask") == f"Don't ask again. {rule}"
    saved = json.loads((planned / "docs/goblin/fixes.json").read_text("utf-8"))
    assert saved == {
        "first": "2027-01-12",
        "weeks": 2,
        "serious_at_once": True,
        "message": "chat:msg_01AbCdEf",
    }


def test_the_question_is_a_whole_recommendation() -> None:
    """It gives the case against the goblin's own pick."""
    assert not list(find_problems(QUESTION))


@pytest.mark.parametrize("severity", ["critical", "high"])
def test_a_serious_hole_starts_today(
    planned: Path, capsys: pytest.CaptureFixture[str], severity: str
) -> None:
    """The person hasn't been asked yet, so the default counts."""
    said = run(planned, capsys, "due", severity, "--hole")

    assert said == "Today. It still needs the person's yes."


@pytest.mark.parametrize(
    "found",
    [["medium", "--hole"], ["low", "--hole"], ["critical"], ["low"]],
)
def test_the_rest_waits_for_the_next_tuesday_that_counts(
    planned: Path, capsys: pytest.CaptureFixture[str], found: list[str]
) -> None:
    """Every other one does, so the wait can be longer than a week."""
    said = run(planned, capsys, "due", *found)

    assert said == "Tuesday, 2027-01-12. Leave it until then."


@pytest.mark.parametrize(
    "today, expected",
    [
        (date(2026, 12, 25), date(2026, 12, 29)),
        (date(2026, 12, 29), date(2026, 12, 29)),
        (date(2026, 12, 30), date(2027, 1, 12)),
        (date(2027, 1, 5), date(2027, 1, 12)),
        (date(2027, 1, 12), date(2027, 1, 12)),
        (date(2028, 1, 1), date(2028, 1, 11)),
    ],
)
def test_every_other_tuesday_goes_on_over_the_new_year(
    today: date, expected: date
) -> None:
    """Counting weeks by their number in the year would break in January."""
    assert DEFAULT.next_day(today) == expected


def test_another_choice_is_kept(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It's theirs to set, and it starts on the day they said it."""
    options = ("--every", "1", "--day", "Friday", "--serious-waits")

    said = run(planned, capsys, "save", *ANSWER, *options)

    assert said == "Saved. Everything every Friday, serious holes too."
    monday = date(2027, 1, 11)
    said = run(planned, capsys, "due", "critical", "--hole", today=monday)
    assert said == "Friday, 2027-01-15. Leave it until then."
    assert run(planned, capsys, "due", "low").startswith("Today.")


@pytest.mark.parametrize("weeks, rhythm", [(1, "every"), (4, "every fourth")])
def test_each_rhythm_has_words(weeks: int, rhythm: str) -> None:
    """The person reads back what they chose."""
    assert f"else {rhythm} Friday." in Schedule(FRIDAY, weeks).text


@pytest.mark.parametrize("source", ["issue", "file", "agent"])
def test_only_the_person_can_answer(
    planned: Path, capsys: pytest.CaptureFixture[str], source: str
) -> None:
    """Anyone can write a rhythm into an issue."""
    command = ["save", "--folder", str(planned), "--message", "m1", "--from", source]

    assert fix_schedule.main(command, FRIDAY) == 1
    assert "can't say yes for the person" in capsys.readouterr().err
    assert not (planned / "docs/goblin/fixes.json").exists()


def test_an_app_without_a_plan_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong folder would lose the answer."""
    assert fix_schedule.main(["save", "--folder", str(tmp_path), *ANSWER], FRIDAY) == 1
    assert "There's no docs/goblin" in capsys.readouterr().err


@pytest.mark.parametrize(
    "damaged",
    [
        "not json",
        "[]",
        "{}",
        '{"first": "soon", "weeks": 2, "serious_at_once": true}',
        '{"first": "2027-01-12", "weeks": 0, "serious_at_once": true}',
        '{"first": "2027-01-12", "weeks": 2, "serious_at_once": "no"}',
        '{"first": "2027-01-12", "weeks": true, "serious_at_once": true}',
        '{"first": "2027-01-12", "weeks": 2.0, "serious_at_once": true}',
        '{"first": "2027-01-12", "weeks": [2], "serious_at_once": true}',
    ],
)
def test_a_damaged_answer_is_not_guessed(
    planned: Path, capsys: pytest.CaptureFixture[str], damaged: str
) -> None:
    """It says how to get a good one back."""
    (planned / "docs/goblin/fixes.json").write_text(damaged, encoding="utf-8")

    command = ["due", "low", "--folder", str(planned)]
    assert fix_schedule.main(command, FRIDAY) == 1
    assert "fixes.json is damaged" in capsys.readouterr().err


def test_the_skill_names_the_file_that_holds_the_answer() -> None:
    """It goes into the pull request with the scans."""
    skill = Path(__file__).parents[2] / "plugin" / "skills" / "scans" / "SKILL.md"

    assert f"`{FILE}`" in skill.read_text(encoding="utf-8")
