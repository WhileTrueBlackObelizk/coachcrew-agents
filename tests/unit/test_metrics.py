"""RunMetrics counts are derived from the RunReport."""

from datetime import UTC, datetime

from coachcrew.models.run_report import AgentRecord, AgentStatus, RunReport
from coachcrew.observability.metrics import RunMetrics


def _report(agents: dict[str, AgentRecord], llm_calls: int) -> RunReport:
    return RunReport(
        run_id="run-1", started_at=datetime.now(UTC), agents=agents, llm_calls=llm_calls
    )


def test_clean_run_has_no_retries_or_degradation() -> None:
    agents = {
        "planner": AgentRecord(agent="planner", status=AgentStatus.OK, attempts=1),
        "training": AgentRecord(agent="training", status=AgentStatus.OK, attempts=1),
    }
    metrics = RunMetrics.from_report(_report(agents, llm_calls=2))
    assert metrics == RunMetrics(llm_calls=2)


def test_retries_fallbacks_degraded_and_timeouts_are_counted() -> None:
    agents = {
        "planner": AgentRecord(agent="planner", status=AgentStatus.RETRIED_OK, attempts=2),
        "training": AgentRecord(
            agent="training",
            status=AgentStatus.FALLBACK_USED,
            attempts=4,
            errors=["LLMTimeoutError: slow"],
            fallback_level="fallback_model",
        ),
        "nutrition": AgentRecord(
            agent="nutrition",
            status=AgentStatus.TIMED_OUT,
            attempts=3,
            errors=["LLMTimeoutError: slow", "LLMTimeoutError: slow"],
        ),
        "recovery": AgentRecord(
            agent="recovery",
            status=AgentStatus.DEGRADED,
            attempts=3,
            errors=["LLMError: down"],
            fallback_level="template",
        ),
    }
    metrics = RunMetrics.from_report(_report(agents, llm_calls=12))
    assert metrics.llm_calls == 12
    assert metrics.retries == 1 + 3 + 2 + 2
    assert metrics.fallbacks == 1
    assert metrics.degraded_sections == 2
    assert metrics.timeouts == 3


def test_planner_failure_is_not_a_degraded_section() -> None:
    agents = {"planner": AgentRecord(agent="planner", status=AgentStatus.FAILED, attempts=3)}
    assert RunMetrics.from_report(_report(agents, llm_calls=3)).degraded_sections == 0
