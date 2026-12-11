import pytest

from coachcrew.resilience.circuit_breaker import CircuitBreaker


class FakeClock:
    """A clock that only moves when the test says so."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def make_breaker(
    threshold: int = 3, reset_timeout: float = 30.0
) -> tuple[CircuitBreaker, FakeClock]:
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=threshold, reset_timeout=reset_timeout, clock=clock)
    return breaker, clock


def test_starts_closed_and_allows_calls() -> None:
    breaker, _ = make_breaker()

    assert breaker.state == "closed"
    assert breaker.allow() is True


def test_opens_after_threshold_consecutive_failures() -> None:
    breaker, _ = make_breaker(threshold=3)

    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state == "closed"
    assert breaker.allow() is True

    breaker.record_failure()
    assert breaker.state == "open"
    assert breaker.allow() is False


def test_success_resets_the_failure_count() -> None:
    breaker, _ = make_breaker(threshold=3)

    breaker.record_failure()
    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()
    breaker.record_failure()

    assert breaker.state == "closed"


def test_open_refuses_calls_until_reset_timeout_passed() -> None:
    breaker, clock = make_breaker(threshold=1, reset_timeout=30.0)
    breaker.record_failure()

    clock.now += 29.9

    assert breaker.allow() is False
    assert breaker.state == "open"


def test_after_reset_timeout_one_trial_call_is_allowed() -> None:
    breaker, clock = make_breaker(threshold=1, reset_timeout=30.0)
    breaker.record_failure()

    clock.now += 30.0

    assert breaker.allow() is True
    assert breaker.state == "half_open"
    assert breaker.allow() is False  # the trial is still running


def test_successful_trial_closes_the_breaker() -> None:
    breaker, clock = make_breaker(threshold=1, reset_timeout=30.0)
    breaker.record_failure()
    clock.now += 30.0
    assert breaker.allow() is True

    breaker.record_success()

    assert breaker.state == "closed"
    assert breaker.allow() is True
    assert breaker.allow() is True


def test_failed_trial_opens_the_breaker_again() -> None:
    breaker, clock = make_breaker(threshold=1, reset_timeout=30.0)
    breaker.record_failure()
    clock.now += 30.0
    assert breaker.allow() is True

    breaker.record_failure()

    assert breaker.state == "open"
    assert breaker.allow() is False
    clock.now += 29.0
    assert breaker.allow() is False
    clock.now += 1.0
    assert breaker.allow() is True


def test_failure_in_half_open_reopens_at_once() -> None:
    breaker, clock = make_breaker(threshold=3, reset_timeout=10.0)
    for _ in range(3):
        breaker.record_failure()
    clock.now += 10.0
    assert breaker.allow() is True

    breaker.record_failure()

    assert breaker.state == "open"


def test_threshold_must_be_at_least_one() -> None:
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=0)
