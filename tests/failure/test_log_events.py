"""Log events of failing runs: the expected events appear, carry run_id and leak no secrets.

Uses structlog's capture_logs, so the events are checked without parsing stderr. Waits are fake.
"""

from typing import Any

import structlog
from pydantic import SecretStr
from structlog.testing import capture_logs

from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import run_pipeline
from coachcrew.llm.chaos import AgentChaos, ChaosConfig, ChaosLLMClient
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.run_report import AgentStatus
from coachcrew.resilience.retry import RetryPolicy
from coachcrew.resilience.runner import AgentRuntime
from tests.factories import make_profile
from tests.failure.conftest import FakeSleep

SECRET_NOTE = "SECRET-NOTE-123"
SECRET_KEY = "sk-test-123"


def _deps(config: ChaosConfig, *, settings: Settings | None = None) -> GraphDeps:
    """Chaos on the primary model, and on the fallback too if the config says so."""
    primary = ChaosLLMClient(FakeLLMClient(default=demo_response), config)
    fallback_inner = FakeLLMClient(default=demo_response)
    fallback = (
        ChaosLLMClient(fallback_inner, config) if config.apply_to_fallback else fallback_inner
    )
    runtime = AgentRuntime(
        primary_llm=primary,
        fallback_llm=fallback,
        retry_policy=RetryPolicy(max_attempts=3, base_delay=0.01, jitter=0.0),
        timeout_seconds=0.05,
        sleep=FakeSleep(),
    )
    return GraphDeps(
        runtime=runtime,
        llm=primary,
        settings=settings or Settings(_env_file=None),
    )


def _events(logs: list[dict[str, Any]], name: str, agent: str) -> list[dict[str, Any]]:
    return [entry for entry in logs if entry["event"] == name and entry.get("agent") == agent]


async def test_transient_timeout_logs_fault_retry_and_success() -> None:
    config = ChaosConfig(
        hang_seconds=1.0,
        agents={"nutrition": AgentChaos(fault="timeout", fail_first_n=1)},
    )
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        await run_pipeline(make_profile(), _deps(config), run_id="run-transient")

    names = [entry["event"] for entry in logs]
    assert "chaos_fault_injected" in names
    retries = _events(logs, "agent_retry", "nutrition")
    assert retries and retries[0]["attempt"] == 1
    succeeded = _events(logs, "agent_succeeded", "nutrition")
    assert succeeded, names


async def test_happy_run_logs_exactly_one_agent_succeeded_per_agent() -> None:
    config = ChaosConfig(hang_seconds=1.0, agents={})
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        result = await run_pipeline(make_profile(), _deps(config), run_id="run-happy")

    assert result.report.success is True
    for agent in ("planner", "training", "nutrition", "recovery"):
        assert len(_events(logs, "agent_succeeded", agent)) == 1, agent


async def test_permanent_primary_failure_logs_fallback_used() -> None:
    config = ChaosConfig(
        hang_seconds=1.0,
        agents={"nutrition": AgentChaos(fault="exception", probability=1.0)},
    )
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        result = await run_pipeline(make_profile(), _deps(config), run_id="run-fallback")

    assert _events(logs, "fallback_used", "nutrition")
    assert result.report.agents["nutrition"].status == AgentStatus.FALLBACK_USED


async def test_primary_and_fallback_down_logs_agent_degraded() -> None:
    config = ChaosConfig(
        hang_seconds=1.0,
        apply_to_fallback=True,
        agents={"nutrition": AgentChaos(fault="exception", probability=1.0)},
    )
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        result = await run_pipeline(make_profile(), _deps(config), run_id="run-degraded")

    assert _events(logs, "agent_degraded", "nutrition")
    assert result.report.agents["nutrition"].status == AgentStatus.DEGRADED


async def test_planner_down_logs_agent_failed_and_unsuccessful_run_finish() -> None:
    config = ChaosConfig(
        hang_seconds=1.0,
        apply_to_fallback=True,
        agents={"planner": AgentChaos(fault="exception", probability=1.0)},
    )
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        result = await run_pipeline(make_profile(), _deps(config), run_id="run-planner")

    assert result.report.success is False
    assert _events(logs, "agent_failed", "planner")
    finished = [entry for entry in logs if entry["event"] == "run_finished"]
    assert len(finished) == 1
    assert finished[0]["success"] is False


async def test_every_event_has_run_id_and_no_secret_leaks() -> None:
    config = ChaosConfig(
        hang_seconds=1.0,
        apply_to_fallback=True,
        agents={"recovery": AgentChaos(fault="exception", probability=1.0)},
    )
    settings = Settings(_env_file=None, anthropic_api_key=SecretStr(SECRET_KEY))
    profile = make_profile(notes=SECRET_NOTE)
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        await run_pipeline(profile, _deps(config, settings=settings), run_id="run-secrets")

    assert logs, "expected log events"
    for entry in logs:
        assert entry.get("run_id") == "run-secrets", entry["event"]
        dumped = " ".join(str(value) for value in entry.values())
        assert SECRET_NOTE not in dumped, entry["event"]
        assert SECRET_KEY not in dumped, entry["event"]
