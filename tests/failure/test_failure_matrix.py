"""Failure matrix: each worker x each fault type, once transient and once permanent.

Transient: the fault hits only the first call of the primary model, and the fallback model is clean.
Permanent: every call of the primary and the fallback model is faulty, so the template is used.
The planner and the two other workers are always healthy.
"""

import pytest

from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import run_pipeline
from coachcrew.llm.chaos import AgentChaos, ChaosConfig, ChaosLLMClient, FaultType
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.plan import SectionSource
from coachcrew.models.run_report import AgentStatus
from coachcrew.resilience.retry import RetryPolicy
from coachcrew.resilience.runner import AgentRuntime
from tests.factories import make_profile
from tests.failure.conftest import FakeSleep

WORKERS = ["training", "nutrition", "recovery"]

TRANSIENT_EXPECTED: dict[FaultType, tuple[AgentStatus, SectionSource]] = {
    "timeout": (AgentStatus.RETRIED_OK, "llm"),
    "exception": (AgentStatus.FALLBACK_USED, "fallback_model"),
    "rate_limit": (AgentStatus.RETRIED_OK, "llm"),
    "invalid_json": (AgentStatus.OK, "llm"),
    "schema_violation": (AgentStatus.OK, "llm"),
    "empty": (AgentStatus.RETRIED_OK, "llm"),
    "slow": (AgentStatus.OK, "llm"),
}

PERMANENT_EXPECTED: dict[FaultType, tuple[AgentStatus, SectionSource]] = {
    "timeout": (AgentStatus.DEGRADED, "template"),
    "exception": (AgentStatus.DEGRADED, "template"),
    "rate_limit": (AgentStatus.DEGRADED, "template"),
    "invalid_json": (AgentStatus.DEGRADED, "template"),
    "schema_violation": (AgentStatus.DEGRADED, "template"),
    "empty": (AgentStatus.DEGRADED, "template"),
    "slow": (AgentStatus.OK, "llm"),
}


def _deps(config: ChaosConfig) -> GraphDeps:
    """Scripted clients with chaos on the primary, and on the fallback if the config says so."""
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
    return GraphDeps(runtime=runtime, llm=primary, settings=Settings(_env_file=None))


def _config(worker: str, fault: FaultType, *, permanent: bool) -> ChaosConfig:
    """One worker gets one fault. Tiny hang and delay times keep the tests fast."""
    spec = (
        AgentChaos(fault=fault, probability=1.0, delay_seconds=0.01)
        if permanent
        else AgentChaos(fault=fault, fail_first_n=1, delay_seconds=0.01)
    )
    return ChaosConfig(
        hang_seconds=1.0,
        apply_to_fallback=permanent,
        agents={worker: spec},
    )


async def _check(worker: str, fault: FaultType, *, permanent: bool) -> None:
    expected = (PERMANENT_EXPECTED if permanent else TRANSIENT_EXPECTED)[fault]
    mode = "permanent" if permanent else "transient"
    result = await run_pipeline(
        make_profile(),
        _deps(_config(worker, fault, permanent=permanent)),
        run_id=f"{mode}-{worker}-{fault}",
    )

    assert result.report.success is True
    assert result.plan is not None
    assert result.report.agents[worker].status == expected[0]
    assert result.plan.section_sources[worker] == expected[1]
    for other in WORKERS:
        if other != worker:
            assert result.report.agents[other].status == AgentStatus.OK
            assert result.plan.section_sources[other] == "llm"


@pytest.mark.parametrize("fault", list(TRANSIENT_EXPECTED))
@pytest.mark.parametrize("worker", WORKERS)
async def test_transient_fault_matrix(worker: str, fault: FaultType) -> None:
    await _check(worker, fault, permanent=False)


@pytest.mark.parametrize("fault", list(PERMANENT_EXPECTED))
@pytest.mark.parametrize("worker", WORKERS)
async def test_permanent_fault_matrix(worker: str, fault: FaultType) -> None:
    await _check(worker, fault, permanent=True)
