"""Structured logging with structlog: JSON lines on stderr, run_id context and key redaction."""

import logging
import sys
from typing import cast

import structlog
from structlog.typing import EventDict, WrappedLogger

# Keys containing one of these parts get their value replaced (no secrets or profile notes).
SENSITIVE_KEY_PARTS: tuple[str, ...] = ("api_key", "token", "secret", "password", "notes")


def _redact(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    """Replace the values of sensitive keys with '[REDACTED]'."""
    for key in list(event_dict):
        lowered = key.lower()
        if lowered.endswith("_tokens"):  # token counts (input_tokens, ...) are not secrets
            continue
        if any(part in lowered for part in SENSITIVE_KEY_PARTS):
            event_dict[key] = "[REDACTED]"
    return event_dict


def configure_logging(level: str = "INFO", *, json: bool = True) -> None:
    """Configure structlog once per process. json=False gives readable console output."""
    min_level = logging.getLevelNamesMapping()[level.upper()]
    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer() if json else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redact,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(min_level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str = "coachcrew") -> structlog.stdlib.BoundLogger:
    """Return a named logger. Use logger.info("event_name", key=value, ...)."""
    return cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))


def bind_run_id(run_id: str) -> None:
    """Attach run_id to every following log line in this context."""
    structlog.contextvars.bind_contextvars(run_id=run_id)


def clear_run_context() -> None:
    """Remove all contextvars bound for the current run."""
    structlog.contextvars.clear_contextvars()
