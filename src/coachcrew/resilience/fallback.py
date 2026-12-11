"""Fallback chain: try the best strategy first, then cheaper ones.

For one agent the levels are, in order: the primary model, a smaller fallback model, and a
deterministic template. Each step runs only if the previous one failed. Every error is kept, so
the run report can say what went wrong on each level.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Generic, Literal, TypeVar

from coachcrew.resilience.errors import AgentFailedError, sanitize_error

T = TypeVar("T")

FallbackLevelName = Literal["primary", "fallback_model", "template"]


@dataclass
class FallbackStep(Generic[T]):
    """One level of the chain: a name and an async function that produces the value."""

    level: FallbackLevelName
    run: Callable[[], Awaitable[T]]


@dataclass
class FallbackResult(Generic[T]):
    """The value of the first successful level, plus the errors of the levels before it."""

    value: T
    level: FallbackLevelName
    errors: list[BaseException] = field(default_factory=list)


async def run_fallback_chain(steps: list[FallbackStep[T]]) -> FallbackResult[T]:
    """Run the steps in order and return the first success.

    Raises `ValueError` if `steps` is empty. If every step fails, raises `AgentFailedError`
    with the sanitized last error in its message.
    """
    if not steps:
        raise ValueError("run_fallback_chain needs at least one step")
    errors: list[BaseException] = []
    for step in steps:
        try:
            value = await step.run()
        except Exception as exc:
            errors.append(exc)
            continue
        return FallbackResult(value=value, level=step.level, errors=errors)
    last = sanitize_error(errors[-1])
    raise AgentFailedError(agent="", message=f"all fallback levels failed: {last}")
