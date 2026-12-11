"""Failure tests: what the plan and the RunReport say when agents fail at each level."""

import pytest

from coachcrew.fallbacks import TEMPLATES
from coachcrew.graph.run import run_pipeline
from coachcrew.models.run_report import AgentStatus
from coachcrew.resilience.errors import ConfigurationError, LLMConnectionError
from tests.factories import make_profile, make_training_plan
from tests.failure.conftest import DepsFactory

VALID_TRAINING = make_training_plan(training_days_per_week=3).model_dump_json()


async def test_worker_retry_then_success_reports_retried_ok(make_deps: DepsFactory) -> None:
    deps = make_deps({"training": [LLMConnectionError("down"), VALID_TRAINING]})

    result = await run_pipeline(make_profile(), deps, run_id="retry-ok")

    record = result.report.agents["training"]
    assert record.status == AgentStatus.RETRIED_OK
    assert record.attempts == 2
    assert record.fallback_level == "none"
    assert result.plan is not None
    assert result.plan.section_sources["training"] == "llm"
    assert result.report.success is True
    assert result.report.degraded is False


async def test_worker_primary_exhausted_uses_fallback_model(make_deps: DepsFactory) -> None:
    deps = make_deps(
        {"training": [LLMConnectionError("down")]},
        fallback_scripts={"training": [VALID_TRAINING]},
    )

    result = await run_pipeline(make_profile(), deps, run_id="fallback-model")

    record = result.report.agents["training"]
    assert record.status == AgentStatus.FALLBACK_USED
    assert record.fallback_level == "fallback_model"
    assert record.attempts == 4  # three failed primary attempts and one fallback attempt
    assert result.plan is not None
    assert result.plan.section_sources["training"] == "fallback_model"
    assert result.report.success is True
    assert result.report.degraded is False


async def test_worker_all_llms_fail_returns_template_section_degraded(
    make_deps: DepsFactory,
) -> None:
    deps = make_deps(
        {"training": [LLMConnectionError("down")]},
        fallback_scripts={"training": [LLMConnectionError("fallback down")]},
    )

    result = await run_pipeline(make_profile(), deps, run_id="template")

    record = result.report.agents["training"]
    assert record.status == AgentStatus.DEGRADED
    assert record.fallback_level == "template"
    assert record.attempts == 6
    assert result.plan is not None
    assert result.plan.training is not None
    assert result.plan.section_sources["training"] == "template"
    assert "training: generated from template" in result.plan.warnings
    assert result.plan.degraded is True
    assert result.report.success is True
    assert result.report.degraded is True


async def test_worker_and_template_fail_marks_section_unavailable(
    make_deps: DepsFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_template(profile: object) -> object:
        raise ConfigurationError("template is broken")

    monkeypatch.setitem(TEMPLATES, "training", broken_template)
    deps = make_deps(
        {"training": [LLMConnectionError("down")]},
        fallback_scripts={"training": [LLMConnectionError("fallback down")]},
    )

    result = await run_pipeline(make_profile(), deps, run_id="unavailable")

    record = result.report.agents["training"]
    assert record.status == AgentStatus.FAILED
    assert record.fallback_level == "none"
    assert result.plan is not None
    assert result.plan.training is None
    assert result.plan.section_sources["training"] == "unavailable"
    assert "training: unavailable" in result.plan.warnings
    assert result.report.success is True
    assert result.report.degraded is True


async def test_planner_failure_is_explicit_run_failure(make_deps: DepsFactory) -> None:
    deps = make_deps(
        {"planner": [LLMConnectionError("down")]},
        fallback_scripts={"planner": [LLMConnectionError("fallback down")]},
    )

    result = await run_pipeline(make_profile(), deps, run_id="planner-failed")

    assert result.plan is None
    assert result.report.success is False
    assert result.report.error is not None
    assert result.report.error.startswith("planner failed after all fallbacks")
    assert result.report.agents["planner"].status == AgentStatus.FAILED
    assert result.report.agents["planner"].attempts == 6


async def test_degraded_run_still_returns_other_sections(make_deps: DepsFactory) -> None:
    deps = make_deps(
        {"training": [LLMConnectionError("down")]},
        fallback_scripts={"training": [LLMConnectionError("fallback down")]},
    )

    result = await run_pipeline(make_profile(), deps, run_id="partial")

    assert result.plan is not None
    assert result.plan.training is not None
    assert result.plan.nutrition is not None
    assert result.plan.recovery is not None
    assert result.plan.section_sources["nutrition"] == "llm"
    assert result.plan.section_sources["recovery"] == "llm"
    assert result.report.success is True
    assert result.report.degraded is True
    assert result.report.agents["nutrition"].status == AgentStatus.OK
