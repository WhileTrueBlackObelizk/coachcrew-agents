"""Circuit breaker: stop calling a failing provider for a while.

The breaker has three states:
- closed: calls are allowed. After `failure_threshold` failures in a row it opens.
- open: calls are refused until `reset_timeout` seconds have passed.
- half_open: after the wait, exactly one trial call is allowed. Success closes the breaker,
  failure opens it again for another full wait.

The clock is injected, so tests can move time forward without sleeping.
After `allow()` returns True, the caller must report the outcome with `record_success()` or
`record_failure()`.
"""

import time
from collections.abc import Callable
from typing import Literal

BreakerState = Literal["closed", "open", "half_open"]


class CircuitBreaker:
    """Refuses calls after repeated failures and lets one trial call through after a pause."""

    def __init__(
        self,
        failure_threshold: int = 3,
        reset_timeout: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError(f"failure_threshold must be at least 1, got {failure_threshold}")
        self._failure_threshold = failure_threshold
        self._reset_timeout = reset_timeout
        self._clock = clock
        self.state: BreakerState = "closed"
        self._consecutive_failures = 0
        self._opened_at = 0.0
        self._trial_in_flight = False

    def allow(self) -> bool:
        """Return True if a call may be made now. In half_open only the first caller gets True."""
        if self.state == "closed":
            return True
        if self.state == "open":
            if self._clock() - self._opened_at < self._reset_timeout:
                return False
            self.state = "half_open"
            self._trial_in_flight = False
        # half_open: one trial call at a time
        if self._trial_in_flight:
            return False
        self._trial_in_flight = True
        return True

    def record_success(self) -> None:
        """A call succeeded: close the breaker and forget earlier failures."""
        self.state = "closed"
        self._consecutive_failures = 0
        self._trial_in_flight = False

    def record_failure(self) -> None:
        """A call failed: count it, and open the breaker when the limit is reached."""
        if self.state == "half_open":
            self._open()
            return
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._failure_threshold:
            self._open()

    def _open(self) -> None:
        self.state = "open"
        self._opened_at = self._clock()
        self._trial_in_flight = False
