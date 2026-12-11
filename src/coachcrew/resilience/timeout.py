"""Per-call timeout for agent LLM calls.

A hanging provider must not block the whole run. `with_timeout` stops waiting after a fixed number
of seconds, cancels the call and raises `LLMTimeoutError`, which is retryable, so the retry loop
can try again.
"""

import asyncio
from collections.abc import Awaitable
from typing import TypeVar

from coachcrew.resilience.errors import LLMTimeoutError

T = TypeVar("T")


async def with_timeout(awaitable: Awaitable[T], seconds: float, *, agent: str = "") -> T:
    """Await `awaitable` for at most `seconds` seconds.

    On timeout the awaited call is cancelled and `LLMTimeoutError` is raised.
    `seconds` must be greater than zero.
    """
    if seconds <= 0:
        raise ValueError(f"timeout must be greater than 0, got {seconds}")
    try:
        async with asyncio.timeout(seconds):
            return await awaitable
    except TimeoutError as exc:
        raise LLMTimeoutError(f"{agent or 'call'} timed out after {seconds}s") from exc
