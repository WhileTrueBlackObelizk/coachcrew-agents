import asyncio
import random
import time
from collections.abc import Awaitable

import pytest

from coachcrew.resilience.errors import LLMTimeoutError
from coachcrew.resilience.retry import RetryPolicy, retry_async
from coachcrew.resilience.timeout import with_timeout


class FakeSleep:
    """Records the requested delays and returns immediately."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


async def test_fast_call_returns_value() -> None:
    async def fast() -> str:
        return "done"

    assert await with_timeout(fast(), 1.0, agent="planner") == "done"


async def test_slow_call_times_out_and_is_cancelled() -> None:
    cancelled = False

    async def slow() -> str:
        nonlocal cancelled
        try:
            await asyncio.sleep(1)
            return "too late"
        except asyncio.CancelledError:
            cancelled = True
            raise

    started = time.monotonic()
    with pytest.raises(LLMTimeoutError, match=r"training timed out after 0\.05s"):
        await with_timeout(slow(), 0.05, agent="training")
    elapsed = time.monotonic() - started

    assert elapsed < 0.5
    assert cancelled


async def test_timeout_error_is_retryable() -> None:
    with pytest.raises(LLMTimeoutError) as info:
        await with_timeout(asyncio.sleep(1), 0.01)
    assert info.value.retryable
    assert str(info.value) == "call timed out after 0.01s"


async def test_non_positive_timeout_is_rejected() -> None:
    async def fast() -> str:
        return "done"

    pending = fast()
    try:
        with pytest.raises(ValueError):
            await with_timeout(pending, 0)
    finally:
        pending.close()  # never awaited because the timeout check fails first


async def test_timeout_inside_retry_loop_recovers_after_hangs() -> None:
    sleep = FakeSleep()
    policy = RetryPolicy(max_attempts=3, base_delay=0.01, jitter=0.0)
    calls: list[int] = []

    async def hang_then_ok(attempt: int) -> str:
        calls.append(attempt)
        if attempt < 3:
            await asyncio.sleep(1)
        return "ok"

    def attempt_with_timeout(attempt: int) -> Awaitable[str]:
        return with_timeout(hang_then_ok(attempt), 0.05, agent="nutrition")

    result, attempts = await retry_async(
        attempt_with_timeout, policy, sleep=sleep, rng=random.Random(0)
    )

    assert result == "ok"
    assert attempts == 3
    assert calls == [1, 2, 3]
    assert len(sleep.delays) == 2
