"""A test says when it can't tell, and what its answer does and doesn't show."""

import json
import re
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
import side_by_side
from goblin.design.ab import STATE, Plan, Trial, TrialError, save_trial
from goblin.design.ab_result import (
    LIMITS,
    LUCK,
    STOP_NOW,
    TOO_SHORT,
    UNEVEN_SPLIT,
    Totals,
    add_log,
    add_up,
    find_range,
    read_result,
)

PLAN = Plan("big-button", "/", "small", "big", "book", "POST /bookings", 10.0, 15.0)
STARTED = Trial(PLAN, "2027-01-04")
A_WEEK_ON = date(2027, 1, 11)
LEADERS = re.compile(r"better|worse|\d%|in 100")


def counted(*numbers: int, start: str = "0a1b2c3d", name: str = "big-button") -> str:
    """Return the line that the app writes to its log."""
    saw_a, did_a, saw_b, did_b = numbers
    return (
        f"side-by-side {name} {start} "
        f"saw-a={saw_a} did-a={did_a} saw-b={saw_b} did-b={did_b}\n"
    )


def with_counts(*numbers: int) -> Trial:
    """Return a test that counted this many people."""
    return add_log(STARTED, counted(*numbers))


def test_twelve_visits_name_no_winner() -> None:
    """All six who saw the new one booked, and that still says nothing."""
    said = read_result(with_counts(6, 0, 6, 6), A_WEEK_ON)

    assert said[0] == "Can't tell yet."
    assert said[1] == ("12 people so far: 6 got today's version and 6 got the new one.")
    assert "It needs 686 for each" in said[2]
    assert len(said) == 3
    assert not LEADERS.search("\n".join(said))


@pytest.mark.parametrize(("saw_a", "saw_b"), [(685, 686), (686, 685)])
def test_both_versions_need_enough_people(saw_a: int, saw_b: int) -> None:
    """One person short is still short, because the number was settled before."""
    said = read_result(with_counts(saw_a, 60, saw_b, 200), A_WEEK_ON)

    assert said[0] == "Can't tell yet."


def test_a_busy_day_isnt_a_week() -> None:
    """The people of one Monday aren't everyone."""
    trial = with_counts(900, 90, 900, 180)

    assert read_result(trial, date(2027, 1, 10))[-1] == TOO_SHORT
    assert read_result(trial, A_WEEK_ON)[0] == "The new version did better."


def test_says_what_an_answer_shows_and_what_it_doesnt() -> None:
    """The range matters as much as the winner."""
    said = read_result(with_counts(1000, 100, 1000, 150), A_WEEK_ON)

    assert said == [
        "The new version did better.",
        "Of 100 people, 10.0 did it with today's version and 15.0 with the new one "
        "(100 of 1,000, and 150 of 1,000).",
        "The real difference is probably between 2.1 and 7.9 more people in 100. "
        "Where in there, nobody can say.",
        LUCK,
        STOP_NOW,
        "",
        *LIMITS,
    ]


def test_todays_version_can_win_too() -> None:
    """Then the page stays as it is."""
    said = read_result(with_counts(1000, 150, 1000, 100), A_WEEK_ON)

    assert said[0] == "Today's version did better."
    assert "between 2.1 and 7.9 more people in 100" in said[2]
    assert LUCK in said


def test_no_clear_difference_is_an_answer() -> None:
    """It says how big a difference could have been missed."""
    said = read_result(with_counts(1000, 100, 1000, 110), A_WEEK_ON)

    assert said[0] == "No clear difference."
    assert "anywhere from 1.7 worse to 3.7 better in 100" in said[2]
    assert "Keep the one you like best." in said[2]
    assert LUCK not in said


def test_a_split_that_luck_doesnt_make_is_a_mistake() -> None:
    """A page that breaks for one half would look like a result."""
    assert read_result(with_counts(1000, 100, 1153, 200), A_WEEK_ON) == [UNEVEN_SPLIT]
    assert UNEVEN_SPLIT not in read_result(with_counts(1000, 100, 1152, 200), A_WEEK_ON)


def test_a_test_that_was_stopped_early_settles_nothing() -> None:
    """It says so plainly, and it doesn't ask to wait any longer."""
    stopped = replace(with_counts(500, 50, 500, 90), stopped="2027-01-20")

    said = read_result(stopped, date(2027, 6, 1))

    assert said[0] == "Can't tell."
    assert said[2].startswith("It was stopped before enough people saw it")
    assert not LEADERS.search("\n".join(said))


def test_the_days_after_the_stop_dont_count() -> None:
    """Reading it later doesn't make a short test long."""
    trial = with_counts(900, 90, 900, 180)

    short = replace(trial, stopped="2027-01-10")
    assert read_result(short, date(2027, 6, 1))[0] == "Can't tell."
    whole = replace(trial, stopped="2027-01-11")
    said = read_result(whole, date(2027, 6, 1))
    assert said[0] == "The new version did better."
    assert STOP_NOW not in said


@pytest.mark.parametrize(
    ("totals", "low", "high"),
    [
        # Newcombe 1998, method 10, examples (a), (b) and (d), with the sides swapped.
        (Totals(80, 48, 70, 56), 0.0524, 0.3339),
        (Totals(10, 3, 10, 9), 0.1705, 0.8090),
        (Totals(29, 0, 56, 5), -0.0381, 0.1926),
    ],
)
def test_the_range_matches_the_published_one(
    totals: Totals, low: float, high: float
) -> None:
    """These are worked examples from the paper that this comes from."""
    found = find_range(totals)

    assert found == pytest.approx((low, high), abs=0.0001)


def test_each_start_of_the_server_adds_its_own_people() -> None:
    """A deploy in the middle of a test starts the count at zero."""
    log = (
        "2027-01-05 INFO GET / 200\n"
        + counted(1, 0, 0, 0)
        + counted(9, 2, 8, 1)
        + counted(4, 1, 5, 3, start="ffffffff")
        + counted(70, 7, 70, 7, name="older-test")
        + '{"message": "'
        + counted(8, 2, 8, 1).strip()
        + '"}'
    )

    once = add_log(STARTED, log)

    assert add_up(once) == Totals(13, 3, 13, 4)
    assert add_log(once, log) == once
    assert add_up(add_log(once, counted(10, 2, 8, 1))) == Totals(14, 3, 13, 4)
    assert not STARTED.runs


@pytest.mark.parametrize(
    "around",
    [
        "{}",
        "{}\r",
        "2027-01-05T10:11:12.345Z {}",
        "2027-01-05 10:11:12,345  {}",
        '{{"time": "10:11:12", "message": "{}"}}',
        '{{"msg":"{}\\n","level":"info"}}',
    ],
)
def test_reads_a_count_the_way_a_host_shows_it(around: str) -> None:
    """Some hosts put the time in front, and some wrap each line in JSON."""
    line = around.format(counted(5, 1, 5, 2).strip())

    assert add_up(add_log(STARTED, f"Started.\n{line}\nGET / 200\n")) == (5, 1, 5, 2)


@pytest.mark.parametrize("around", ["GET /{} 200", "{}x", "{} and more", "note: {}"])
def test_the_same_words_in_other_text_are_no_count(around: str) -> None:
    """A number that isn't the app's would stay in the test for good."""
    line = around.format(counted(5, 1, 5, 2).strip())

    with pytest.raises(TrialError, match="holds no numbers"):
        add_log(STARTED, line)


def test_says_when_the_log_is_the_wrong_one() -> None:
    """Nothing counted isn't the same as nobody came."""
    with pytest.raises(TrialError, match="holds no numbers for big-button"):
        add_log(STARTED, counted(1, 1, 1, 1, name="older-test"))


@pytest.mark.parametrize("numbers", [(5, 6, 5, 5), (5, 5, 5, 6)])
def test_refuses_numbers_that_cant_be_true(numbers: tuple[int, ...]) -> None:
    """More bookings than visitors means that something counts wrong."""
    with pytest.raises(TrialError, match="more people did it than saw the page"):
        with_counts(*numbers)
    assert add_up(with_counts(5, 5, 5, 5)) == Totals(5, 5, 5, 5)


def test_a_plan_alone_has_no_result() -> None:
    """The person may not even have said yes."""
    with pytest.raises(TrialError, match="hasn't started"):
        read_result(replace(STARTED, started=None), A_WEEK_ON)


def test_the_script_keeps_what_it_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The host throws old logs away, so the numbers go in the app's plan."""
    (tmp_path / "docs/goblin").mkdir(parents=True)
    save_trial(tmp_path, STARTED)
    logs = [tmp_path / "1.log", tmp_path / "2.log"]
    logs[0].write_bytes(b"\xff\n" + counted(6, 1, 0, 0).encode())
    logs[1].write_text(counted(0, 0, 6, 2, start="ffffffff"), encoding="utf-8")
    read = ["read", "--folder", str(tmp_path), "--date", "2027-01-05"]

    assert side_by_side.main([*read, "--log", str(logs[0]), "--log", str(logs[1])]) == 0
    assert side_by_side.main(read) == 0

    assert capsys.readouterr().out.count("Can't tell yet.\n12 people so far") == 2
    kept = json.loads((tmp_path / "docs/goblin" / STATE).read_text(encoding="utf-8"))
    assert {*kept["runs"]} == {"0a1b2c3d", "ffffffff"}
