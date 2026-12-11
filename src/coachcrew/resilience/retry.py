"""Retry with exponential backoff and jitter.

Exponential backoff means: wait a little after the first failure, then twice as long after the
second failure, and so on, up to `max_delay`. Waiting gives an overloaded provider time to
recover. Jitter adds a small random extra wait, so many clients do not retry at the same moment.

Only errors marked as retryable (see `is_retryable`) are retried. Everything else is raised at once.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable
from typing import ClassVar, TypeVar

from pydantic import BaseModel, Field

from coachcrew.resilience.errors import (
    CoachCrewError,
    RateLimitError,
    is_retryable,
    sanitize_error,
)

T = TypeVar("T")

SleepFn = Callable[[float], Awaitable[None]]


class RetryPolicy(BaseModel):
    """How many attempts to make and how long to wait between them."""

    max_attempts: int = Field(default=3, ge=1)
    base_delay: float = Field(default=0.5, ge=0)
    max_delay: float = Field(default=8.0, ge=0)
    jitter: float = Field(default=0.1, ge=0, le=1)


class RetryExhaustedError(CoachCrewError):
    """All attempts failed with retryable errors. `last_error` is the error of the last attempt."""

    retryable: ClassVar[bool] = False

    def __init__(self, attempts: int, last_error: BaseException) -> None:
        super().__init__(f"gave up after {attempts} attempts: {sanitize_error(last_error)}")
        self.attempts = attempts
        self.last_error = last_error


def compute_backoff(attempt: int, policy: RetryPolicy, rng: random.Random) -> float:
    """Return the wait in seconds after failed attempt number `attempt` (starting at 1).

    The base wait doubles with every attempt and is capped at `max_delay`.
    Random jitter adds up to `jitter` times the base wait.
    """
    base: float = min(policy.max_delay, policy.base_delay * 2 ** (attempt - 1))
    jitter_part: float = rng.uniform(0, base * policy.jitter)
    return base + jitter_part


async def retry_async(
    fn: Callable[[int], Awaitable[T]],
    policy: RetryPolicy,
    *,
    sleep: SleepFn = asyncio.sleep,
    rng: random.Random | None = None,
    on_retry: Callable[[int, BaseException, float], None] | None = None,
) -> tuple[T, int]:
    """Call `fn(attempt)` until it succeeds or the attempts are used up.

    Returns (result, attempts_used). A non-retryable error is raised at once.
    If every attempt fails with a retryable error, `RetryExhaustedError` is raised.
    A `RateLimitError` with `retry_after` waits at least that long (still capped at `max_delay`).
    `on_retry(attempt, error, delay)` is called before each wait.
    """
    generator = rng if rng is not None else random.Random()
    attempt = 1
    while True:
        try:
            result = await fn(attempt)
            return result, attempt
        except Exception as exc:
            if not is_retryable(exc):
                raise
            if attempt >= policy.max_attempts:
                raise RetryExhaustedError(attempt, exc) from exc
            delay = compute_backoff(attempt, policy, generator)
            if isinstance(exc, RateLimitError) and exc.retry_after is not None:
                delay = min(max(exc.retry_after, delay), policy.max_delay)
            if on_retry is not None:
                on_retry(attempt, exc, delay)
            await sleep(delay)
            attempt += 1
