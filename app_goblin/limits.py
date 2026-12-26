"""Keep one caller from asking so fast that others can't."""

import math
import time
from collections import deque
from collections.abc import Callable

CALLS_A_MINUTE = 60
WINDOW_SECONDS = 60.0
# Room for a busy minute, in about 20 MB of memory at the worst.
MAX_CALLERS = 10_000


class RateLimit:
    """Count each caller's calls over the last minute, in memory only."""

    def __init__(
        self,
        *,
        calls: int = CALLS_A_MINUTE,
        max_callers: int = MAX_CALLERS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Set how many calls fit in a minute, and how many callers to track."""
        self._limit = calls
        self._max_callers = max_callers
        self._clock = clock
        # Each caller's allowed calls. The caller who called last is at the end.
        self._calls: dict[str, deque[float]] = {}

    @property
    def callers(self) -> list[str]:
        """The callers it still remembers, the longest quiet first."""
        return list(self._calls)

    def seconds_left(self, caller: str) -> int:
        """Say how long this caller has to wait, without counting a call."""
        now = self._clock()
        calls = self._calls.get(caller)
        if calls is None or len(calls) < self._limit:
            return 0
        return max(0, math.ceil(WINDOW_SECONDS - (now - calls[0])))

    def seconds_to_wait(self, caller: str) -> int:
        """Count a call and return 0, or refuse it and say how long to wait."""
        now = self._clock()
        self._forget_quiet_callers(now)
        if wait := self.seconds_left(caller):
            return wait
        calls = self._calls.get(caller, deque(maxlen=self._limit))
        # A full deque drops its oldest call, which is over a minute old here.
        calls.append(now)
        self._calls.pop(caller, None)
        self._calls[caller] = calls
        if len(self._calls) > self._max_callers:
            self._forget_quietest_caller()
        return 0

    def _forget_quiet_callers(self, now: float) -> None:
        """Drop everyone whose last call is a minute old."""
        while self._calls:
            quietest = next(iter(self._calls.values()))
            if now - quietest[-1] < WINDOW_SECONDS:
                return
            self._forget_quietest_caller()

    def _forget_quietest_caller(self) -> None:
        """Drop the caller whose last call is the oldest."""
        del self._calls[next(iter(self._calls))]
