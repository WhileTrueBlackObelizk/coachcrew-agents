"""Tests for run_agent: status mapping, attempts, fallback levels, timeouts and the breaker."""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
import structlog

from coachcrew.llm.base import LLMClient, LLMRequest
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.run_report import AgentStatus
from coachcrew.resilience.circuit_breaker import CircuitBreaker
from coachcrew.resilience.errors import ConfigurationError, LLMConnectionError
from coachcrew.resilience.retry import RetryPolicy
from coachcrew.resilience.runner import AgentRuntime, run_agent


@pytest.fixture(autouse=True)
def _reset_logging() -> Iterator[None]:
    """Earlier tests may leave structlog bound to a closed stream. Use the default output here."""
    structlog.reset_defaults()
    yield
    structlog.reset_defaults()


class FakeSleep:
    """Records the requested delays and returns immediately."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


async def _ask(llm: LLMClient) -> str:
    """The agent call used by the tests: one request to the client, answer text returned."""
    response = await llm.complete(LLMRequest(agent="planner", system="s", prompt="p"))
    return response.text


async def _hang(llm: LLMClient) -> str:
    """A call that never answers in time, so the per-attempt timeout fires."""
    await asyncio.sleep(10)
    return "never"


def make_runtime(
    primary: list[Any],
    *,
    fallback: list[Any] | None = None,
    max_attempts: int = 3,
    use_circuit_breaker: bool = False,
    with_fallback: bool = True,
) -> tuple[AgentRuntime, FakeLLMClient, FakeLLMClient | None]:
    """Build a runtime with scripted primary and fallback clients and no real waiting."""
    primary_llm = FakeLLMClient(scripts={"planner": primary})
    fallback_llm = FakeLLMClient(scripts={"planner": fallback or ["fallback answer"]})
    runtime = AgentRuntime(
        primary_llm=primary_llm,
        fallback_llm=fallback_llm if with_fallback else None,
        retry_policy=RetryPolicy(max_attempts=max_attempts, base_delay=0.01, jitter=0.0),
        timeout_seconds=0.05,
        sleep=FakeSleep(),
        use_circuit_breaker=use_circuit_breaker,
    )
    return runtime, primary_llm, fallback_llm if with_fallback else None


async def test_first_attempt_ok_reports_ok_with_one_attempt() -> None:
    runtime, _, _ = make_runtime(["primary answer"])
    outcome = await run_agent("planner", _ask, runtime)
    assert outcome.value == "primary answer"
    assert outcome.source == "llm"
    assert outcome.record.status == AgentStatus.OK
    assert outcome.record.attempts == 1
    assert outcome.record.fallback_level == "none"
    assert outcome.record.errors == []


async def test_fail_once_then_succeed_reports_retried_ok() -> None:
    runtime, primary_llm, _ = make_runtime([LLMConnectionError("down"), "primary answer"])
    outcome = await run_agent("planner", _ask, runtime)
    assert outcome.value == "primary answer"
    assert outcome.record.status == AgentStatus.RETRIED_OK
    assert outcome.record.attempts == 2
    assert len(primary_llm.calls) == 2


async def test_primary_exhausted_uses_fallback_model() -> None:
    runtime, primary_llm, fallback_llm = make_runtime([LLMConnectionError("down")], max_attempts=2)
    outcome = await run_agent("planner", _ask, runtime)
    assert outcome.value == "fallback answer"
    assert outcome.source == "fallback_model"
    assert outcome.record.status == AgentStatus.FALLBACK_USED
    assert outcome.record.fallback_level == "fallback_model"
    # two failed primary attempts plus one successful fallback attempt
    assert outcome.record.attempts == 3
    assert len(primary_llm.calls) == 2
    assert fallback_llm is not None and len(fallback_llm.calls) == 1
    assert outcome.record.errors == ["LLMConnectionError: down"]


async def test_both_llms_fail_uses_template_and_reports_degraded() -> None:
    runtime, _, _ = make_runtime([LLMConnectionError("down")], fallback=[LLMConnectionError("no")])
    outcome = await run_agent("planner", _ask, runtime, template=lambda: "template answer")
    assert outcome.value == "template answer"
    assert outcome.source == "template"
    assert outcome.record.status == AgentStatus.DEGRADED
    assert outcome.record.fallback_level == "template"
    assert outcome.record.attempts == 6
    assert len(outcome.record.errors) == 2


async def test_no_template_and_all_llms_fail_reports_failed() -> None:
    runtime, _, _ = make_runtime([LLMConnectionError("down")], fallback=[LLMConnectionError("no")])
    outcome = await run_agent("planner", _ask, runtime)
    assert outcome.value is None
    assert outcome.source == "unavailable"
    assert outcome.record.status == AgentStatus.FAILED
    assert outcome.record.attempts == 6


async def test_last_error_is_timeout_reports_timed_out() -> None:
    runtime, _, _ = make_runtime([], with_fallback=False, max_attempts=1)
    outcome = await run_agent("planner", _hang, runtime)
    assert outcome.value is None
    assert outcome.record.status == AgentStatus.TIMED_OUT
    assert outcome.record.errors == ["LLMTimeoutError: planner timed out after 0.05s"]


async def test_non_retryable_error_skips_remaining_primary_attempts() -> None:
    runtime, primary_llm, _ = make_runtime(
        [ConfigurationError("bad key"), "primary answer"], max_attempts=3
    )
    outcome = await run_agent("planner", _ask, runtime)
    assert outcome.value == "fallback answer"
    assert outcome.record.status == AgentStatus.FALLBACK_USED
    assert len(primary_llm.calls) == 1


async def test_open_breaker_goes_straight_to_template() -> None:
    runtime, primary_llm, fallback_llm = make_runtime(["primary answer"], use_circuit_breaker=True)
    breaker = CircuitBreaker(failure_threshold=1)
    breaker.record_failure()
    runtime.breakers["planner"] = breaker
    outcome = await run_agent("planner", _ask, runtime, template=lambda: "template answer")
    assert outcome.value == "template answer"
    assert outcome.record.status == AgentStatus.DEGRADED
    assert primary_llm.calls == []
    assert fallback_llm is not None and fallback_llm.calls == []


async def test_breaker_records_failed_level_and_opens() -> None:
    runtime, _, _ = make_runtime(
        [LLMConnectionError("down")], fallback=[LLMConnectionError("no")], use_circuit_breaker=True
    )
    runtime.breakers["planner"] = CircuitBreaker(failure_threshold=2)
    outcome = await run_agent("planner", _ask, runtime)
    assert outcome.record.status == AgentStatus.FAILED
    # one failed level for the primary model and one for the fallback model
    assert runtime.breakers["planner"].state == "open"


async def test_template_error_is_recorded_as_failure() -> None:
    runtime, _, _ = make_runtime([LLMConnectionError("down")], fallback=[LLMConnectionError("no")])

    def broken_template() -> str:
        raise ValueError("template broke")

    outcome = await run_agent("planner", _ask, runtime, template=broken_template)
    assert outcome.value is None
    assert outcome.record.status == AgentStatus.FAILED
    assert outcome.record.errors[-1] == "ValueError: template broke"
