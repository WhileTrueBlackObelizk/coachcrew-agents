"""Error taxonomy for CoachCrew.

Every error knows whether a retry can help (`retryable`). The retry helper and the
agent runner use `is_retryable()` instead of guessing from the exception type.
"""

from typing import ClassVar


class CoachCrewError(Exception):
    """Base class for all errors raised by CoachCrew."""

    retryable: ClassVar[bool] = False


class LLMError(CoachCrewError):
    """Generic provider error. A later attempt may succeed."""

    retryable: ClassVar[bool] = True


class LLMConnectionError(LLMError):
    """The provider could not be reached (connection refused, 5xx, DNS)."""

    retryable: ClassVar[bool] = True


class RateLimitError(LLMError):
    """The provider answered HTTP 429. `retry_after` is in seconds if the provider said so."""

    retryable: ClassVar[bool] = True

    def __init__(self, message: str = "rate limited", retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class LLMTimeoutError(LLMError):
    """A call took longer than allowed (raised by the client or by `with_timeout`)."""

    retryable: ClassVar[bool] = True


class InvalidOutputError(CoachCrewError):
    """The model answered, but the answer is not JSON."""

    retryable: ClassVar[bool] = True


class SchemaValidationError(InvalidOutputError):
    """The answer is JSON, but it does not match the expected Pydantic schema."""

    retryable: ClassVar[bool] = True


class EmptyOutputError(InvalidOutputError):
    """The model returned an empty answer."""

    retryable: ClassVar[bool] = True


class ConfigurationError(CoachCrewError):
    """Wrong or missing configuration. Retrying does not help."""

    retryable: ClassVar[bool] = False


class CircuitOpenError(CoachCrewError):
    """The circuit breaker for an agent is open. The call was not made."""

    retryable: ClassVar[bool] = False


class AgentFailedError(CoachCrewError):
    """All strategies for an agent failed (primary, fallback model and template)."""

    retryable: ClassVar[bool] = False

    def __init__(self, agent: str, message: str) -> None:
        super().__init__(message)
        self.agent = agent


class PlannerFailedError(AgentFailedError):
    """The planner failed. Without a planner there is no plan, so the run fails."""

    retryable: ClassVar[bool] = False


def is_retryable(exc: BaseException) -> bool:
    """Return True only for CoachCrew errors marked as retryable.

    Other exceptions (for example a plain ValueError) are never retried.
    """
    return isinstance(exc, CoachCrewError) and exc.retryable


def sanitize_error(exc: BaseException, max_len: int = 200) -> str:
    """Return "<ClassName>: <first line of message>", at most `max_len` chars.

    Used for logs and RunReport.errors.

    The message is cut to its first line so that multi-line provider payloads (which may contain
    prompt text) do not leak into reports.
    """
    lines = str(exc).splitlines()
    first_line = lines[0] if lines else ""
    text = f"{type(exc).__name__}: {first_line}"
    return text[:max_len]
