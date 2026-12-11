"""Structured log events. Every event name must be in KNOWN_EVENTS; sensitive fields are redacted.

Use `log_event("agent_retry", agent="training", attempt=1, delay_s=0.5)` instead of calling the
structlog logger directly. The run_id is added automatically from the structlog contextvars.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import structlog

from coachcrew.logging_setup import SENSITIVE_KEY_PARTS, get_logger
from coachcrew.resilience.errors import sanitize_error

# The event names used across the repo (see CONTRACTS.md, "Logging").
KNOWN_EVENTS: dict[str, str] = {
    "run_started": "info",
    "run_finished": "info",
    "agent_started": "info",
    "agent_succeeded": "info",
    "agent_retry": "warning",
    "agent_timeout": "warning",
    "agent_failed": "warning",
    "fallback_used": "warning",
    "agent_degraded": "warning",
    "circuit_open": "warning",
    "evaluator_verdict": "info",
    "revision_requested": "warning",
    "chaos_fault_injected": "warning",
    "tracing_disabled": "warning",
}
REDACTED = "[REDACTED]"
logger = get_logger()


def _is_sensitive(key: str) -> bool:
    """Keys like api_key, auth_token or notes are sensitive. Token counts are not."""
    lowered = key.lower()
    if lowered.endswith("_tokens"):
        return False
    return any(part in lowered for part in SENSITIVE_KEY_PARTS)


def log_event(event: str, **fields: Any) -> None:
    """Log one known event. Unknown names raise ValueError so typos fail in tests."""
    level = KNOWN_EVENTS.get(event)
    if level is None:
        raise ValueError(f"unknown log event: {event}")
    safe_fields = {
        key: (REDACTED if _is_sensitive(key) else value) for key, value in fields.items()
    }
    getattr(logger, level)(event, **safe_fields)


@contextmanager
def agent_span(agent: str) -> Iterator[None]:
    """Bind `agent` to the log context for one agent call and log its elapsed time on exit.

    Logs `agent_started` on entry, then `agent_succeeded` or `agent_failed` (with the
    sanitized error) with `elapsed_ms`. Use it around one agent call, not together with the
    events that `run_agent` already logs.
    """
    previous = structlog.contextvars.get_contextvars().get("agent")
    structlog.contextvars.bind_contextvars(agent=agent)
    started = time.perf_counter()
    log_event("agent_started", agent=agent)
    try:
        yield
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 1)
        log_event("agent_failed", agent=agent, elapsed_ms=elapsed_ms, error=sanitize_error(exc))
        raise
    else:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 1)
        log_event("agent_succeeded", agent=agent, elapsed_ms=elapsed_ms)
    finally:
        if previous is None:
            structlog.contextvars.unbind_contextvars("agent")
        else:
            structlog.contextvars.bind_contextvars(agent=previous)
