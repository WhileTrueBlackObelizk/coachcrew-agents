"""Structured logging: run_id context, redaction and clearing of the run context."""

import pytest
import structlog
from structlog.testing import capture_logs

from coachcrew.logging_setup import (
    _redact,
    bind_run_id,
    clear_run_context,
    get_logger,
)


@pytest.fixture(autouse=True)
def _clean_context() -> None:
    clear_run_context()


def test_event_carries_bound_run_id() -> None:
    bind_run_id("run-123")
    logger = get_logger("test")
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        logger.info("run_started", agent="planner", attempt=1)
    assert len(logs) == 1
    assert logs[0]["event"] == "run_started"
    assert logs[0]["run_id"] == "run-123"
    assert logs[0]["agent"] == "planner"


def test_clear_run_context_removes_run_id() -> None:
    bind_run_id("run-456")
    clear_run_context()
    with capture_logs([structlog.contextvars.merge_contextvars]) as logs:
        get_logger("test").info("run_finished")
    assert "run_id" not in logs[0]


def test_redact_replaces_api_key_and_notes() -> None:
    event: dict[str, object] = {
        "event": "agent_started",
        "anthropic_api_key": "sk-secret",
        "notes": "knee surgery last year",
        "agent": "training",
    }
    result = _redact(None, "info", event)
    assert result["anthropic_api_key"] == "[REDACTED]"
    assert result["notes"] == "[REDACTED]"
    assert result["agent"] == "training"
    assert result["event"] == "agent_started"


def test_redact_keeps_token_counts() -> None:
    from coachcrew.logging_setup import _redact

    result = _redact(None, "info", {"input_tokens": 12, "auth_token": "abc"})  # type: ignore[arg-type]
    assert result["input_tokens"] == 12
    assert result["auth_token"] == "[REDACTED]"
