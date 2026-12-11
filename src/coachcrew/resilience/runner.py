"""Shared wrapper for every agent call: circuit breaker, timeout, retry and fallback levels.

For one agent the order is: primary model (timeout + retry), then the smaller fallback model
(timeout + retry, if set), then the deterministic template (if given). `run_agent` never raises
for agent errors. It returns an `AgentOutcome`, and the caller decides what a missing value means.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from coachcrew.llm.base import LLMClient
from coachcrew.logging_setup import get_logger
from coachcrew.models.plan import SectionSource
from coachcrew.models.run_report import AgentRecord, AgentStatus, FallbackLevel
from coachcrew.resilience.circuit_breaker import CircuitBreaker
from coachcrew.resilience.errors import (
    AgentFailedError,
    CircuitOpenError,
    LLMTimeoutError,
    sanitize_error,
)
from coachcrew.resilience.fallback import (
    FallbackLevelName,
    FallbackResult,
    FallbackStep,
    run_fallback_chain,
)
from coachcrew.resilience.retry import RetryExhaustedError, RetryPolicy, SleepFn, retry_async
from coachcrew.resilience.timeout import with_timeout

T = TypeVar("T")
logger = get_logger()


@dataclass
class AgentRuntime:
    """Settings and clients shared by all agent calls of a run."""

    primary_llm: LLMClient
    fallback_llm: LLMClient | None
    retry_policy: RetryPolicy
    timeout_seconds: float
    sleep: SleepFn = asyncio.sleep
    rng: random.Random = field(default_factory=lambda: random.Random(0))
    breakers: dict[str, CircuitBreaker] = field(default_factory=dict)
    use_circuit_breaker: bool = False


@dataclass
class AgentOutcome(Generic[T]):
    """What happened to one agent: its value (None if nothing worked), its record and its source."""

    value: T | None
    record: AgentRecord
    source: SectionSource


@dataclass
class _Tally:
    """Counts every LLM attempt of one agent call and keeps the error of each failed level."""

    attempts: int = 0
    failures: list[BaseException] = field(default_factory=list)


async def _llm_level(
    name: str,
    llm: LLMClient,
    call: Callable[[LLMClient], Awaitable[T]],
    runtime: AgentRuntime,
    tally: _Tally,
) -> T:
    """Run `call` against one client with a timeout per attempt, retrying retryable errors."""

    async def attempt(attempt_no: int) -> T:
        tally.attempts += 1
        return await with_timeout(call(llm), runtime.timeout_seconds, agent=name)

    def on_retry(attempt_no: int, exc: BaseException, delay: float) -> None:
        logger.warning(
            "agent_retry",
            agent=name,
            attempt=attempt_no,
            delay=delay,
            error=sanitize_error(exc),
        )

    try:
        value, _ = await retry_async(
            attempt,
            runtime.retry_policy,
            sleep=runtime.sleep,
            rng=runtime.rng,
            on_retry=on_retry,
        )
    except RetryExhaustedError as exhausted:
        raise exhausted.last_error from exhausted
    return value


def _llm_step(
    level: FallbackLevelName,
    llm: LLMClient,
    name: str,
    call: Callable[[LLMClient], Awaitable[T]],
    runtime: AgentRuntime,
    tally: _Tally,
    breaker: CircuitBreaker | None,
) -> FallbackStep[T]:
    """One LLM level of the chain. Reports its outcome to the breaker and the tally."""

    async def run() -> T:
        try:
            value = await _llm_level(name, llm, call, runtime, tally)
        except Exception as exc:
            tally.failures.append(exc)
            if breaker is not None:
                breaker.record_failure()
            raise
        if breaker is not None:
            breaker.record_success()
        return value

    return FallbackStep(level=level, run=run)


def _template_step(template: Callable[[], T], tally: _Tally) -> FallbackStep[T]:
    """The last level: a deterministic template. It needs no LLM."""

    async def run() -> T:
        try:
            return template()
        except Exception as exc:
            tally.failures.append(exc)
            raise

    return FallbackStep(level="template", run=run)


def _breaker_for(name: str, runtime: AgentRuntime) -> CircuitBreaker | None:
    """The breaker of this agent, created on first use. None when breakers are disabled."""
    if not runtime.use_circuit_breaker:
        return None
    if name not in runtime.breakers:
        runtime.breakers[name] = CircuitBreaker()
    return runtime.breakers[name]


def _success_outcome(
    name: str, result: FallbackResult[T], tally: _Tally, duration_ms: float
) -> AgentOutcome[T]:
    """Map the level that worked to the agent status, source and fallback level."""
    errors = [sanitize_error(error) for error in tally.failures]
    level_status: AgentStatus
    fallback_level: FallbackLevel
    source: SectionSource
    if result.level == "primary":
        level_status = AgentStatus.OK if tally.attempts == 1 else AgentStatus.RETRIED_OK
        fallback_level, source = "none", "llm"
        logger.info("agent_succeeded", agent=name, attempt=tally.attempts)
    elif result.level == "fallback_model":
        level_status = AgentStatus.FALLBACK_USED
        fallback_level, source = "fallback_model", "fallback_model"
        logger.warning("fallback_used", agent=name, attempt=tally.attempts)
    else:
        level_status = AgentStatus.DEGRADED
        fallback_level, source = "template", "template"
        logger.warning("agent_degraded", agent=name, attempt=tally.attempts)
    record = AgentRecord(
        agent=name,
        status=level_status,
        attempts=tally.attempts,
        duration_ms=duration_ms,
        errors=errors,
        fallback_level=fallback_level,
    )
    return AgentOutcome(value=result.value, record=record, source=source)


def _failure_outcome(name: str, tally: _Tally, duration_ms: float) -> AgentOutcome[Any]:
    """Nothing worked. The status says whether the last error was a timeout."""
    last = tally.failures[-1] if tally.failures else None
    timed_out = isinstance(last, LLMTimeoutError)
    status = AgentStatus.TIMED_OUT if timed_out else AgentStatus.FAILED
    last_text = sanitize_error(last) if last is not None else "no answer"
    if timed_out:
        logger.warning("agent_timeout", agent=name, attempt=tally.attempts, error=last_text)
    else:
        logger.warning("agent_failed", agent=name, attempt=tally.attempts, error=last_text)
    record = AgentRecord(
        agent=name,
        status=status,
        attempts=tally.attempts,
        duration_ms=duration_ms,
        errors=[sanitize_error(error) for error in tally.failures],
    )
    return AgentOutcome(value=None, record=record, source="unavailable")


async def run_agent(
    name: str,
    call: Callable[[LLMClient], Awaitable[T]],
    runtime: AgentRuntime,
    *,
    template: Callable[[], T] | None = None,
) -> AgentOutcome[T]:
    """Run one agent with the full resilience chain and return the outcome.

    `call` receives the LLM client of the current level and returns the agent's value.
    Status: first attempt OK -> OK; later attempt -> RETRIED_OK; fallback model -> FALLBACK_USED;
    template -> DEGRADED; nothing worked -> TIMED_OUT (last error was a timeout) or FAILED.
    """
    started = time.perf_counter()
    tally = _Tally()
    logger.info("agent_started", agent=name)
    breaker = _breaker_for(name, runtime)
    steps: list[FallbackStep[T]] = []
    if breaker is not None and not breaker.allow():
        logger.warning("circuit_open", agent=name)
        tally.failures.append(CircuitOpenError(f"circuit open for agent {name}"))
    else:
        steps.append(_llm_step("primary", runtime.primary_llm, name, call, runtime, tally, breaker))
        if runtime.fallback_llm is not None:
            steps.append(
                _llm_step(
                    "fallback_model", runtime.fallback_llm, name, call, runtime, tally, breaker
                )
            )
    if template is not None:
        steps.append(_template_step(template, tally))

    result: FallbackResult[T] | None = None
    if steps:
        try:
            result = await run_fallback_chain(steps)
        except AgentFailedError:
            result = None

    duration_ms = (time.perf_counter() - started) * 1000.0
    if result is None:
        return _failure_outcome(name, tally, duration_ms)
    return _success_outcome(name, result, tally, duration_ms)
