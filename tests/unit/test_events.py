"""Structured log events: known names only, sensitive fields redacted, agent_span timing."""

import pytest
import structlog
from structlog.testing import capture_logs

from coachcrew.logging_setup import bind_run_id, clear_run_context
from coachcrew.observability.events import agent_span, log_event


@pytest.fixture(autouse=True)
def _clean_context() -> None:
    clear_run_context()


def test_unknown_event_name_raises() -> None:
    with pytest.raises(ValueError, match="unknown log event"), capture_logs():
        log_event("agent_typo", agent="planner")


def test_known_event_is_logged_with_run_id_and_fields() -> None:
    bind_run_id("run-abc")
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        log_event("agent_retry", agent="training", attempt=1, delay_s=0.5, error="X: y")
    assert logs[0]["event"] == "agent_retry"
    assert logs[0]["log_level"] == "warning"
    assert logs[0]["run_id"] == "run-abc"
    assert logs[0]["delay_s"] == 0.5


def test_sensitive_fields_are_redacted() -> None:
    with capture_logs() as logs:
        log_event(
            "run_started",
            client_id="c1",
            anthropic_api_key="sk-test-123",
            notes="knee surgery",
            input_tokens=12,
        )
    assert logs[0]["anthropic_api_key"] == "[REDACTED]"
    assert logs[0]["notes"] == "[REDACTED]"
    assert logs[0]["input_tokens"] == 12
    assert logs[0]["client_id"] == "c1"


def test_agent_span_logs_start_and_success_with_elapsed_ms() -> None:
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs, agent_span("nutrition"):
        pass
    assert [entry["event"] for entry in logs] == ["agent_started", "agent_succeeded"]
    assert logs[0]["agent"] == "nutrition"
    assert logs[1]["elapsed_ms"] >= 0


def test_agent_span_logs_failure_and_reraises() -> None:
    with capture_logs() as logs, pytest.raises(RuntimeError), agent_span("recovery"):
        raise RuntimeError("boom")
    assert logs[-1]["event"] == "agent_failed"
    assert logs[-1]["error"] == "RuntimeError: boom"
