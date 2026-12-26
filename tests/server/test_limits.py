"""One caller's flood is refused, and nobody else notices."""

from dataclasses import dataclass

from app_goblin.limits import RateLimit

MINUTE = 60.0


@dataclass
class Clock:
    """A clock that moves only when a test moves it."""

    now: float = 0.0

    def __call__(self) -> float:
        """Tell the time."""
        return self.now


def test_refuses_the_61st_call_in_a_minute() -> None:
    """Sixty calls get through, and the next one is told how long to wait."""
    clock = Clock()
    limit = RateLimit(clock=clock)
    first_sixty = [limit.seconds_to_wait("a") for _ in range(60)]
    clock.now = 15.5

    assert first_sixty == [0] * 60
    assert limit.seconds_to_wait("a") == 45


def test_another_caller_still_gets_through() -> None:
    """The limit is for each caller, not for the server."""
    limit = RateLimit(calls=1, clock=Clock())
    limit.seconds_to_wait("a")

    assert limit.seconds_to_wait("a") == MINUTE
    assert limit.seconds_to_wait("b") == 0


def test_lets_a_caller_back_in_after_the_minute() -> None:
    """A refused call doesn't make the wait longer."""
    clock = Clock()
    limit = RateLimit(calls=1, clock=clock)
    limit.seconds_to_wait("a")
    clock.now = MINUTE - 0.1
    refused = limit.seconds_to_wait("a")
    clock.now = MINUTE

    assert refused == 1
    assert limit.seconds_to_wait("a") == 0


def test_a_burst_across_two_minutes_is_still_one_flood() -> None:
    """Any sixty seconds count, not only those on the clock's minute."""
    clock = Clock()
    limit = RateLimit(calls=2, clock=clock)
    limit.seconds_to_wait("a")
    clock.now = 50.0
    limit.seconds_to_wait("a")
    clock.now = MINUTE

    assert limit.seconds_to_wait("a") == 0
    assert limit.seconds_to_wait("a") == 50


def test_forgets_a_caller_after_a_minute() -> None:
    """An address is a personal detail, so it isn't kept."""
    clock = Clock()
    limit = RateLimit(clock=clock)
    limit.seconds_to_wait("a")
    clock.now = 30.0
    limit.seconds_to_wait("b")
    clock.now = MINUTE
    limit.seconds_to_wait("c")

    assert limit.callers == ["b", "c"]


def test_remembers_only_so_many_callers() -> None:
    """A flood from many addresses can't fill the memory."""
    limit = RateLimit(max_callers=2, clock=Clock())
    for caller in ("a", "b", "a", "c"):
        limit.seconds_to_wait(caller)

    assert limit.callers == ["a", "c"]


def test_looking_counts_nothing_and_remembers_nobody() -> None:
    """Asking how long is left doesn't cost a call or a place in the table."""
    clock = Clock()
    limit = RateLimit(calls=1, clock=clock)

    assert limit.seconds_left("a") == 0
    assert limit.callers == []
    assert limit.seconds_to_wait("a") == 0
    clock.now = 59.5
    assert limit.seconds_left("a") == 1
    clock.now = 60.0
    assert limit.seconds_left("a") == 0
