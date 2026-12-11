"""Several faults in one run: two or three workers down, a hanging worker, seeded randomness."""

import time

import pytest

from coachcrew.config import Settings
from coachcrew.fallbacks import TEMPLATES
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import PipelineResult, run_pipeline
from coachcrew.llm.chaos import AgentChaos, ChaosConfig, ChaosLLMClient
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.run_report import AgentStatus
from coachcrew.resilience.errors import ConfigurationError
from coachcrew.resilience.retry import RetryPolicy
from coachcrew.resilience.runner import AgentRuntime
from tests.factories import make_profile
from tests.failure.conftest import FakeSleep

WORKERS = ["training", "nutrition", "recovery"]


def _deps(config: ChaosConfig, *, timeout: float = 0.05) -> GraphDeps:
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
        timeout_seconds=timeout,
        sleep=FakeSleep(),
    )
    return GraphDeps(runtime=runtime, llm=primary, settings=Settings(_env_file=None))


def _down(*workers: str) -> ChaosConfig:
    """The given workers crash on every model. Everything else is healthy."""
    return ChaosConfig(
        hang_seconds=1.0,
        apply_to_fallback=True,
        agents={
            worker: AgentChaos(fault="exception", probability=1.0, delay_seconds=0.01)
            for worker in workers
        },
    )


async def test_two_workers_down_give_two_templates_and_a_degraded_plan() -> None:
    result = await run_pipeline(
        make_profile(), _deps(_down("training", "nutrition")), run_id="two-down"
    )

    assert result.plan is not None
    assert result.plan.section_sources == {
        "training": "template",
        "nutrition": "template",
        "recovery": "llm",
    }
    assert result.report.success is True
    assert result.report.degraded is True


async def test_all_workers_down_give_three_templates() -> None:
    result = await run_pipeline(make_profile(), _deps(_down(*WORKERS)), run_id="all-down")

    assert result.plan is not None
    assert all(result.plan.section_sources[worker] == "template" for worker in WORKERS)
    assert result.report.success is True
    assert result.report.degraded is True


async def test_all_workers_down_and_templates_broken_fail_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken_template(profile: object) -> object:
        raise ConfigurationError("template is broken")

    for worker in WORKERS:
        monkeypatch.setitem(TEMPLATES, worker, broken_template)

    result = await run_pipeline(make_profile(), _deps(_down(*WORKERS)), run_id="no-sections")

    assert result.plan is None
    assert result.report.success is False
    assert result.report.error == "all workers failed: no plan section could be produced"


async def test_hanging_worker_does_not_block_the_others() -> None:
    # Training hangs on the primary model for 1 s; the timeout is 0.05 s, so it falls back quickly.
    config = ChaosConfig(
        hang_seconds=1.0,
        apply_to_fallback=False,
        agents={"training": AgentChaos(fault="timeout", probability=1.0)},
    )

    started = time.perf_counter()
    result = await run_pipeline(make_profile(), _deps(config), run_id="hang")
    elapsed = time.perf_counter() - started

    assert elapsed < 1.0
    assert result.report.agents["training"].status == AgentStatus.FALLBACK_USED
    assert result.report.agents["nutrition"].status == AgentStatus.OK
    assert result.report.agents["recovery"].status == AgentStatus.OK
    assert result.report.success is True


def _flaky(seed: int) -> ChaosConfig:
    """Random faults on all workers, 50 % per call. Same seed must give the same run."""
    return ChaosConfig(
        seed=seed,
        hang_seconds=1.0,
        apply_to_fallback=True,
        agents={
            worker: AgentChaos(fault="exception", probability=0.5, delay_seconds=0.01)
            for worker in WORKERS
        },
    )


def _outcome_summary(result: PipelineResult) -> dict[str, tuple[str, str]]:
    """Status and section source per worker, the parts of a run that must be reproducible."""
    plan = result.plan
    return {
        agent: (str(record.status), plan.section_sources.get(agent, "-") if plan else "-")
        for agent, record in result.report.agents.items()
        if agent in WORKERS
    }


async def test_seeded_flaky_run_is_reproducible() -> None:
    first = await run_pipeline(make_profile(), _deps(_flaky(seed=42)), run_id="flaky-a")
    second = await run_pipeline(make_profile(), _deps(_flaky(seed=42)), run_id="flaky-b")

    assert _outcome_summary(first) == _outcome_summary(second)
    # The seed must actually inject something, otherwise the check proves nothing.
    assert any(status != str(AgentStatus.OK) for status, _ in _outcome_summary(first).values())
