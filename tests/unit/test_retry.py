import random
from collections.abc import Awaitable, Callable

import pytest

from coachcrew.resilience.errors import (
    ConfigurationError,
    LLMConnectionError,
    RateLimitError,
)
from coachcrew.resilience.retry import (
    RetryExhaustedError,
    RetryPolicy,
    compute_backoff,
    retry_async,
)


class FakeSleep:
    """Records the requested delays and returns immediately."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


def make_flaky(
    fail_times: int, error: BaseException
) -> tuple[list[int], Callable[[int], Awaitable[str]]]:
    """Return (calls, fn). fn fails `fail_times` times with `error`, then returns "ok"."""
    calls: list[int] = []

    async def fn(attempt: int) -> str:
        calls.append(attempt)
        if len(calls) <= fail_times:
            raise error
        return "ok"

    return calls, fn


async def test_success_on_first_try_has_no_sleep() -> None:
    sleep = FakeSleep()
    calls, fn = make_flaky(0, LLMConnectionError("down"))

    result, attempts = await retry_async(fn, RetryPolicy(), sleep=sleep, rng=random.Random(0))

    assert result == "ok"
    assert attempts == 1
    assert calls == [1]
    assert sleep.delays == []


async def test_fails_twice_then_succeeds() -> None:
    sleep = FakeSleep()
    policy = RetryPolicy(max_attempts=3, base_delay=0.5, jitter=0.1)
    calls, fn = make_flaky(2, LLMConnectionError("down"))

    result, attempts = await retry_async(fn, policy, sleep=sleep, rng=random.Random(0))

    assert result == "ok"
    assert attempts == 3
    assert calls == [1, 2, 3]
    assert len(sleep.delays) == 2
    # Base waits are 0.5 then 1.0; jitter is at most 10 % on top, so the order holds.
    assert sleep.delays[0] <= sleep.delays[1]


async def test_non_retryable_error_is_raised_after_one_call() -> None:
    sleep = FakeSleep()
    calls, fn = make_flaky(5, ConfigurationError("missing key"))

    with pytest.raises(ConfigurationError):
        await retry_async(fn, RetryPolicy(max_attempts=5), sleep=sleep, rng=random.Random(0))

    assert calls == [1]
    assert sleep.delays == []


async def test_exhausted_raises_retry_exhausted_with_last_error() -> None:
    sleep = FakeSleep()
    policy = RetryPolicy(max_attempts=3)
    calls, fn = make_flaky(10, LLMConnectionError("still down"))

    with pytest.raises(RetryExhaustedError) as info:
        await retry_async(fn, policy, sleep=sleep, rng=random.Random(0))

    assert info.value.attempts == 3
    assert isinstance(info.value.last_error, LLMConnectionError)
    assert calls == [1, 2, 3]
    assert len(sleep.delays) == 2  # no wait after the last attempt


def test_backoff_is_capped_at_max_delay() -> None:
    policy = RetryPolicy(base_delay=1.0, max_delay=4.0, jitter=0.0)
    rng = random.Random(0)

    assert compute_backoff(1, policy, rng) == 1.0
    assert compute_backoff(2, policy, rng) == 2.0
    assert compute_backoff(3, policy, rng) == 4.0
    assert compute_backoff(10, policy, rng) == 4.0


def test_jitter_stays_within_bounds() -> None:
    policy = RetryPolicy(base_delay=1.0, max_delay=100.0, jitter=0.5)
    rng = random.Random(0)

    for attempt in range(1, 6):
        base = min(policy.max_delay, policy.base_delay * 2 ** (attempt - 1))
        delay = compute_backoff(attempt, policy, rng)
        assert base <= delay <= base * (1 + policy.jitter)


async def test_retry_after_is_honored() -> None:
    sleep = FakeSleep()
    policy = RetryPolicy(max_attempts=2, base_delay=0.1, max_delay=10.0, jitter=0.0)
    _, fn = make_flaky(1, RateLimitError("slow down", retry_after=3.0))

    result, attempts = await retry_async(fn, policy, sleep=sleep, rng=random.Random(0))

    assert result == "ok"
    assert attempts == 2
    assert sleep.delays == [3.0]


async def test_retry_after_is_capped_at_max_delay() -> None:
    sleep = FakeSleep()
    policy = RetryPolicy(max_attempts=2, base_delay=0.1, max_delay=2.0, jitter=0.0)
    _, fn = make_flaky(1, RateLimitError("slow down", retry_after=30.0))

    await retry_async(fn, policy, sleep=sleep, rng=random.Random(0))

    assert sleep.delays == [2.0]


async def test_on_retry_gets_correct_attempt_numbers() -> None:
    seen: list[tuple[int, str, float]] = []
    policy = RetryPolicy(max_attempts=4, base_delay=0.5, jitter=0.0)
    _, fn = make_flaky(2, LLMConnectionError("down"))

    def record(attempt: int, exc: BaseException, delay: float) -> None:
        seen.append((attempt, type(exc).__name__, delay))

    await retry_async(fn, policy, sleep=FakeSleep(), rng=random.Random(0), on_retry=record)

    assert seen == [(1, "LLMConnectionError", 0.5), (2, "LLMConnectionError", 1.0)]


async def test_same_seed_gives_same_delays() -> None:
    policy = RetryPolicy(max_attempts=4, base_delay=0.5, jitter=0.5)

    async def run_with_seed(seed: int) -> list[float]:
        sleep = FakeSleep()
        _, fn = make_flaky(3, LLMConnectionError("down"))
        await retry_async(fn, policy, sleep=sleep, rng=random.Random(seed))
        return sleep.delays

    first = await run_with_seed(7)
    second = await run_with_seed(7)

    assert first == second
    assert len(first) == 3
