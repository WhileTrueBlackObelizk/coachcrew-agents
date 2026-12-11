"""Tests for RunReport, AgentStatus and EvaluatorVerdict."""

from datetime import UTC, datetime

from coachcrew.models import (
    AgentRecord,
    AgentStatus,
    EvaluatorVerdict,
    JudgeResult,
    RuleViolation,
    RunReport,
)


def test_run_report_serializes_datetimes() -> None:
    started = datetime(2026, 1, 2, 10, 30, tzinfo=UTC)
    finished = datetime(2026, 1, 2, 10, 31, 5, tzinfo=UTC)
    report = RunReport(
        run_id="run-1",
        started_at=started,
        finished_at=finished,
        success=True,
        agents={
            "planner": AgentRecord(agent="planner", status=AgentStatus.OK, attempts=1),
        },
        verdict=EvaluatorVerdict(
            decision="accepted",
            judge=JudgeResult(score=8.5, comments=["clear"]),
        ),
    )
    restored = RunReport.model_validate_json(report.model_dump_json())
    assert restored.started_at == started
    assert restored.finished_at == finished
    assert restored == report


def test_agent_status_has_exactly_six_string_values() -> None:
    assert {status.value for status in AgentStatus} == {
        "ok",
        "retried_ok",
        "fallback_used",
        "degraded",
        "failed",
        "timed_out",
    }
    assert AgentStatus.TIMED_OUT == "timed_out"


def test_evaluator_verdict_default_lists_are_independent() -> None:
    first = EvaluatorVerdict(decision="revise")
    second = EvaluatorVerdict(decision="accepted")
    first.violations.append(
        RuleViolation(rule_id="training.week_count", section="training", message="x")
    )
    first.feedback["training"] = "fix weeks"
    assert second.violations == []
    assert second.feedback == {}


def test_run_report_default_lists_are_independent() -> None:
    first = RunReport(run_id="a", started_at=datetime(2026, 1, 1, tzinfo=UTC))
    second = RunReport(run_id="b", started_at=datetime(2026, 1, 1, tzinfo=UTC))
    first.agents["x"] = AgentRecord(agent="x", status=AgentStatus.FAILED)
    assert second.agents == {}
