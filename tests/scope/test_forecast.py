"""Each size gets a range of time from finished epics, or an honest "can't say yet"."""

import json
import shutil
from pathlib import Path

import forecast
import pytest
import scope
from goblin.scope.forecast import Pace, find_pace, say_time
from goblin.scope.history import Took

from tests.github.conftest import fake_github, key
from tests.github.fake import FakeGitHub
from tests.scope import finished
from tests.scope.conftest import HERE, change, page
from tests.scope.finished import TOOK, put_history
from tests.status.apps import HOME

__all__ = ["fake_github", "key"]

# Issues and days. Four went at about the same pace, and one was held up for weeks.
FIVE = [(4, 2.0), (8, 5.0), (5, 3.0), (6, 2.4), (3, 30.0)]


def took(*epics: tuple[int, float]) -> tuple[Took, ...]:
    """Return a history with these sizes and days."""
    return tuple(
        Took(repo=7, epic=number, size=size, days=days, checks=1, reviews=1)
        for number, (size, days) in enumerate(epics, 1)
    )


def a_pace(low: float, high: float) -> Pace:
    """Return a pace, in days for one piece of work."""
    return Pace(low, high, epics=5, held=4, smallest=3, largest=8)


@pytest.fixture(name="github")
def github_with_a_history(fake: FakeGitHub, _key: None) -> FakeGitHub:
    """Five epics were finished before."""
    finished.finish_an_epic(fake)
    save(fake, 5)
    return fake


def save(fake: FakeGitHub, number: int) -> None:
    """Pretend that the first of the five epics were saved."""
    lines = [
        json.dumps(TOOK | {"epic": epic, "size": size, "days": days})
        for epic, (size, days) in enumerate(FIVE[:number], 1)
    ]
    put_history(fake, "\n".join(lines))


def show(fake: FakeGitHub, app: Path, code: int = 0) -> None:
    """Ask for the forecast."""
    assert forecast.main(["show", "--folder", str(app)], api=fake.url) == code


@pytest.mark.parametrize("number", [0, 1, 2])
def test_too_few_epics_give_no_forecast(number: int) -> None:
    """Two can agree by chance."""
    assert find_pace(took(*FIVE[:number])) is None


def test_five_epics_give_a_range_that_holds_four_of_them() -> None:
    """The one that was held up for weeks doesn't stretch it."""
    pace = find_pace(took(*FIVE))

    assert pace
    fits = [pace.low * size <= days <= pace.high * size for size, days in FIVE]
    assert fits == [True, True, True, True, False]
    assert (pace.low, pace.high) == pytest.approx((0.4, 0.625))
    assert (pace.epics, pace.held, pace.smallest, pace.largest) == (5, 4, 3, 8)


@pytest.mark.parametrize(
    "number, held", [(3, 3), (4, 4), (5, 4), (6, 5), (9, 8), (10, 8), (11, 9)]
)
def test_the_range_holds_four_in_five(number: int, held: int) -> None:
    """With three or four epics that's all of them."""
    days = [1.1**each for each in range(number)]

    pace = find_pace(took(*((1, each) for each in days)))

    assert pace
    assert pace.held == held
    assert sum(pace.low <= each <= pace.high for each in days) == held


def test_a_tie_goes_to_the_slower_range() -> None:
    """Being done early is the better surprise."""
    pace = find_pace(took((1, 1), (1, 2), (1, 2), (1, 2), (1, 4)))

    assert pace
    assert (pace.low, pace.high) == (2, 4)


@pytest.mark.parametrize(
    "low, high, pieces, said",
    [
        (0.5, 1, 6, "3 to 6 days"),
        (0.5, 1, 2, "1 to 2 days"),
        (0.4, 0.7, 4, "1 to 3 days"),
        (0.05, 0.1, 2, "2 to 5 hours"),
        (0.01, 0.02, 1, "a few minutes to 1 hour"),
        (0.5, 0.5, 1, "12 to 13 hours"),
        (0.1, 0.1, 5, "12 to 13 hours"),
        (1, 1, 3, "3 to 4 days"),
        (0.04, 0.05, 1, "a few minutes to 2 hours"),
        (1 / 24, 1 / 12, 1, "1 to 2 hours"),
        (1 / 24, 2, 1, "1 hour to 2 days"),
        (0.5, 1, 1, "12 hours to 1 day"),
        (0.4, 0.98, 1, "9 to 24 hours"),
        (0.5, 1, 0, "nothing to build"),
    ],
)
def test_a_time_is_never_one_number(
    low: float, high: float, pieces: int, said: str
) -> None:
    """Rounding makes a range wider, and never narrower."""
    assert say_time(a_pace(low, high), pieces) == said


def test_each_size_gets_a_time(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The table says what it rests on, too."""
    capsys.readouterr()
    show(github, app)

    said = capsys.readouterr().out
    first = json.loads(page(app, "spec.json"))["features"][0]
    row = next(line for line in said.splitlines() if first["name"] in line)
    times = [say_time(a_pace(0.4, 0.625), size["issues"]) for size in first["sizes"]]
    assert row == f"| {first['name']} | {' | '.join(times)} |"
    assert said.startswith("App Goblin's picks, about ")
    assert "from 5 finished epics of 3 to 8 pieces of work. 4 of them fit" in said


def test_the_total_goes_by_the_sizes_they_chose(
    github: FakeGitHub, app: Path, brief: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The picks don't matter anymore after that."""
    path = app.parent / "brief.md"
    path.write_text(brief, encoding="utf-8")
    assert scope.main(["apply", "--folder", str(app), "--brief", str(path)]) == 0
    capsys.readouterr()

    show(github, app)
    before = capsys.readouterr().out
    biggest = json.loads(page(app, "spec.json"))["features"][0]
    assert change(app, biggest["id"], "Bloated") == 0
    capsys.readouterr()
    show(github, app)
    after = capsys.readouterr().out

    assert before.startswith("The sizes they chose, about ")
    assert before.splitlines()[0] != after.splitlines()[0]


def test_what_the_app_does_today_takes_no_time(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only what's left to build counts."""
    shutil.copy(HERE / "half_built.json", app / "docs/goblin/spec.json")
    capsys.readouterr()
    show(github, app)

    assert "| nothing to build |" in capsys.readouterr().out


def test_two_epics_are_too_few(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """It says how many it takes, and gives no number to plan with."""
    save(github, 2)
    capsys.readouterr()
    show(github, app)

    assert capsys.readouterr().out == (
        "There's too little to go on for a time. It takes 3 finished epics. So far: "
        "2.\n"
    )


def test_someones_first_app_has_no_history(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """There's no private repo yet, or this session can't see it. Both are said."""
    del github.answers["GET", HOME]
    capsys.readouterr()
    show(github, app)

    said = capsys.readouterr().out
    assert "So far: none." in said
    assert "Can't reach o/app-goblin-apps" in said


def test_a_damaged_history_gives_no_forecast(
    github: FakeGitHub, app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A wrong line could bend every number."""
    put_history(github, "{")
    capsys.readouterr()
    show(github, app, code=1)

    assert "Line 1 of epics.jsonl" in capsys.readouterr().err


def test_an_app_without_a_spec_says_so(
    github: FakeGitHub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """There are no sizes to forecast."""
    show(github, tmp_path, code=1)

    assert "Write the spec's data first." in capsys.readouterr().err
