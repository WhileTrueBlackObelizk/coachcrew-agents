"""Graph-level degradation: a failed revision keeps the earlier section, a failed planner stops."""

import pytest

from coachcrew.config import Settings
from coachcrew.fallbacks import TEMPLATES
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import run_pipeline
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient, ScriptItem
from coachcrew.models.plan import TrainingPlan
from coachcrew.models.run_report import AgentStatus
from coachcrew.resilience.errors import LLMConnectionError
from coachcrew.resilience.retry import RetryPolicy
from coachcrew.resilience.runner import AgentRuntime
from tests.factories import make_profile, make_training_plan


async def _no_sleep(seconds: float) -> None:
    """Retry waits are skipped in tests."""


def make_deps(
    primary: dict[str, list[ScriptItem]],
    fallback: dict[str, list[ScriptItem]] | None = None,
) -> GraphDeps:
    """Deps with a runtime: one attempt per level, no real waiting, scripted LLM levels."""
    primary_llm = FakeLLMClient(scripts=primary, default=demo_response)
    fallback_llm = FakeLLMClient(scripts=fallback or {}, default=demo_response)
    runtime = AgentRuntime(
        primary_llm=primary_llm,
        fallback_llm=fallback_llm,
        retry_policy=RetryPolicy(max_attempts=1, base_delay=0.0, jitter=0.0),
        timeout_seconds=1.0,
        sleep=_no_sleep,
    )
    settings = Settings(_env_file=None)
    return GraphDeps(runtime=runtime, llm=primary_llm, settings=settings)


async def test_failed_revision_keeps_previous_training_with_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Round 1: a valid plan that breaks a rule (7 training days, the client has 3) is answered,
    # so the evaluator asks for a revision.
    # Every later training call fails, and the template fails too, so the revision is unavailable.
    invalid = make_training_plan(training_days_per_week=7).model_dump_json()
    down = LLMConnectionError("provider down")
    deps = make_deps(
        {"training": [invalid, down]},
        {"training": [LLMConnectionError("fallback down")]},
    )

    def broken_template(profile: object) -> TrainingPlan:
        raise ValueError("template broke")

    monkeypatch.setitem(TEMPLATES, "training", broken_template)

    result = await run_pipeline(make_profile(), deps, run_id="kept-revision")

    assert result.plan is not None
    assert result.plan.training is not None
    assert result.plan.section_sources["training"] == "llm"
    assert result.plan.degraded is True
    assert any("training: revision failed" in warning for warning in result.plan.warnings)
    assert result.report.agents["training"].status == AgentStatus.FAILED
    assert result.report.degraded is True
    assert result.report.success is True


async def test_planner_failure_is_explicit_run_failure() -> None:
    down = LLMConnectionError("provider down")
    deps = make_deps({"planner": [down]}, {"planner": [LLMConnectionError("fallback down")]})

    result = await run_pipeline(make_profile(), deps, run_id="planner-down")

    assert result.plan is None
    assert result.report.success is False
    assert result.report.error is not None
    assert result.report.error.startswith("planner failed after all fallbacks")
    assert result.report.agents["planner"].status == AgentStatus.FAILED
    # the run stops after the planner, so no worker or evaluator record exists
    assert "evaluator" not in result.report.agents


async def test_healthy_run_reports_evaluator_record_and_not_degraded() -> None:
    deps = make_deps({})

    result = await run_pipeline(make_profile(), deps, run_id="healthy")

    assert result.report.success is True
    assert result.report.degraded is False
    assert result.report.agents["evaluator"].status == AgentStatus.OK
    assert result.report.agents["evaluator"].attempts == 0
