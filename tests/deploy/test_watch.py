"""Each deploy is followed until it's settled, and a bad one is taken back."""

from collections.abc import Callable, Iterator
from itertools import chain, repeat
from pathlib import Path

import deploy
import pytest
from goblin.deploy.record import change_live
from goblin.deploy.site import Answer, Ask
from goblin.deploy.watch import Clock, Outcome, explain, follow, look

NEW, OLD = "a" * 40, "b" * 40
ADDRESS = "https://sample-salon.up.railway.app"
TEN_MINUTES = 600


class FakeClock:
    """A clock that only moves when someone waits or asks a slow app."""

    def __init__(self) -> None:
        """Start at zero."""
        self.time = 0.0

    def pass_by(self, seconds: float) -> None:
        """Let some time go by."""
        self.time += seconds

    def as_clock(self) -> Clock:
        """Return it in the form that the script takes."""
        return Clock(lambda: self.time, self.pass_by)


@pytest.fixture(name="clock")
def make_clock() -> FakeClock:
    """Return a clock that's at zero."""
    return FakeClock()


def up(version: str) -> Answer:
    """Return what a healthy version answers."""
    return Answer(200, version=version)


BROKEN = Answer(500, version=NEW)
DOWN = Answer(502)


def app_that_answers(*answers: Answer) -> Ask:
    """Return an app that gives one answer to each look, and then the last again."""
    each: Iterator[Answer] = chain(answers, repeat(answers[-1]))
    held = {}

    def ask(_: str, path: str) -> Answer:
        if path == "/health":
            held["now"] = next(each)
        return held["now"]

    return ask


@pytest.mark.parametrize(
    ("answers", "outcome"),
    [
        ([up(OLD), up(OLD), up(NEW)], Outcome.LIVE),
        ([up(OLD), up(NEW), DOWN, up(NEW)], Outcome.LIVE),
        ([DOWN, DOWN, DOWN, DOWN, DOWN, DOWN, DOWN, up(NEW)], Outcome.LIVE),
        ([up(OLD), BROKEN], Outcome.BROKEN),
        ([up(OLD), up(NEW), up(NEW), DOWN], Outcome.BROKEN),
        ([BROKEN], Outcome.BROKEN),
        ([DOWN], Outcome.BROKEN),
        ([up(OLD)], Outcome.NEVER_CAME),
        ([up("")], Outcome.SILENT),
    ],
)
def test_settles_each_deploy_within_ten_minutes(
    clock: FakeClock, answers: list[Answer], outcome: Outcome
) -> None:
    """An app that was down all along may be waiting for this very version."""
    report = follow(app_that_answers(*answers), NEW, 8, clock.as_clock())

    assert report.outcome is outcome
    assert clock.time < TEN_MINUTES


@pytest.mark.parametrize(
    ("answer", "outcome"),
    [
        (up(""), Outcome.LIVE),
        (up(OLD), Outcome.LIVE),
        (up(NEW), Outcome.NEVER_CAME),
        (DOWN, Outcome.BROKEN),
    ],
)
def test_going_back_can_be_proven_for_a_version_that_doesnt_name_itself(
    clock: FakeClock, answer: Answer, outcome: Outcome
) -> None:
    """It may be from before the app said which version it is."""
    report = follow(app_that_answers(answer), OLD, 8, clock.as_clock(), going_back=True)

    assert report.outcome is outcome


def test_a_broken_version_is_called_out_within_a_minute(clock: FakeClock) -> None:
    """People are looking at an error meanwhile."""
    follow(app_that_answers(up(OLD), BROKEN), NEW, 8, clock.as_clock())

    assert clock.time == 60


def test_a_slow_app_cant_stretch_the_time(clock: FakeClock) -> None:
    """Each look can take a while when nothing answers."""

    def ask(_: str, __: str) -> Answer:
        clock.pass_by(10)
        return Answer(None)

    follow(ask, NEW, 8, clock.as_clock())

    assert clock.time < TEN_MINUTES


def site(health: Answer, front: Answer) -> Ask:
    """Return an app with these two answers."""
    return lambda _, path: health if path == "/health" else front


def test_a_broken_front_page_counts_even_when_the_health_check_passes() -> None:
    """Visitors see the page and not the health check."""
    seen = look(site(up(NEW), Answer(500, version=NEW)))

    assert (seen.version, seen.problem) == (NEW, "the front page answered 500")


def test_a_front_page_may_send_people_to_a_sign_in() -> None:
    """An app for members does that."""
    assert look(site(up(NEW), Answer(302, version=NEW))).problem is None


def test_two_versions_that_take_turns_are_neither() -> None:
    """Right at the switch, one request can still reach the old one."""
    assert look(site(up(NEW), up(OLD))).version == ""


@pytest.mark.parametrize(
    ("answer", "words"),
    [
        (up(NEW), "aaaaaaa is live and healthy, and it's open to real people."),
        (
            Answer(200, "<p>Test version. Everything", NEW),
            "aaaaaaa is live and healthy, and it's a test version.",
        ),
        (up(OLD), "aaaaaaa didn't go live. bbbbbbb is still up and healthy,"),
        (up(""), "doesn't say which version it is."),
        (
            BROKEN,
            "The live app is broken: /health answered 500. Go back to bbbbbbb on "
            f"Railway now, then run this again with --commit {OLD} --before {OLD}.",
        ),
    ],
)
def test_says_what_happened_and_what_to_do(
    clock: FakeClock, answer: Answer, words: str
) -> None:
    """The goblin acts on these words."""
    report = follow(app_that_answers(answer), NEW, 8, clock.as_clock())

    assert words in explain(report, NEW, OLD)


@pytest.fixture(name="planned")
def app_with_a_plan(tmp_path: Path) -> Path:
    """Return an app with a planning folder."""
    (tmp_path / "docs/goblin").mkdir(parents=True)
    return tmp_path


@pytest.fixture(name="watch")
def watch_command(
    planned: Path, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> Callable[[Answer], int]:
    """Return a way to run the command on an app that gives one answer."""
    change_live(planned, address=ADDRESS)
    monkeypatch.setattr(deploy, "Clock", clock.as_clock)

    def run(answer: Answer) -> int:
        monkeypatch.setattr(
            deploy,
            "open_site",
            lambda address, _: {ADDRESS: app_that_answers(answer)}[address],
        )
        return deploy.main(["watch", str(planned), "--commit", NEW, "--before", OLD])

    return run


def test_only_a_healthy_new_version_ends_well(
    watch: Callable[[Answer], int], capsys: pytest.CaptureFixture[str]
) -> None:
    """A skill can go by the exit code alone."""
    assert watch(up(NEW)) == 0
    assert capsys.readouterr().out == (
        "aaaaaaa is live and healthy, and it's open to real people.\n"
    )

    assert watch(BROKEN) == 1
    assert "Go back to bbbbbbb" in capsys.readouterr().err

    assert watch(up(OLD)) == 1
    assert "didn't go live" in capsys.readouterr().err


def test_an_app_with_no_address_has_nothing_to_watch(
    planned: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The first live version is checked by another command."""
    code = deploy.main(["watch", str(planned), "--commit", NEW, "--before", OLD])

    assert code == 1
    assert 'Run "deploy.py live" first.' in capsys.readouterr().err


def test_a_short_commit_is_refused(planned: Path) -> None:
    """It would never match what the app says."""
    with pytest.raises(SystemExit):
        deploy.main(["watch", str(planned), "--commit", "a" * 7, "--before", OLD])
