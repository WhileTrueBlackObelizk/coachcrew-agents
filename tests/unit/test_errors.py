import pytest

from coachcrew.resilience.errors import (
    AgentFailedError,
    CircuitOpenError,
    CoachCrewError,
    ConfigurationError,
    EmptyOutputError,
    InvalidOutputError,
    LLMConnectionError,
    LLMError,
    LLMTimeoutError,
    PlannerFailedError,
    RateLimitError,
    SchemaValidationError,
    is_retryable,
    sanitize_error,
)


def _make(cls: type[Exception]) -> Exception:
    if cls is AgentFailedError or cls is PlannerFailedError:
        return cls("planner", "boom")
    return cls("boom")


@pytest.mark.parametrize(
    ("cls", "expected"),
    [
        (CoachCrewError, False),
        (LLMError, True),
        (LLMConnectionError, True),
        (RateLimitError, True),
        (LLMTimeoutError, True),
        (InvalidOutputError, True),
        (SchemaValidationError, True),
        (EmptyOutputError, True),
        (ConfigurationError, False),
        (CircuitOpenError, False),
        (AgentFailedError, False),
        (PlannerFailedError, False),
    ],
)
def test_retryable_table(cls: type[Exception], expected: bool) -> None:
    assert is_retryable(_make(cls)) is expected


def test_builtin_value_error_is_not_retryable() -> None:
    assert is_retryable(ValueError("x")) is False


def test_timeout_is_an_llm_error_and_retryable() -> None:
    assert issubclass(LLMTimeoutError, LLMError)
    assert is_retryable(LLMTimeoutError("slow")) is True


def test_rate_limit_keeps_retry_after() -> None:
    err = RateLimitError()
    assert str(err) == "rate limited"
    assert err.retry_after is None
    err2 = RateLimitError("slow down", retry_after=2.5)
    assert err2.retry_after == 2.5
    assert str(err2) == "slow down"


def test_agent_failed_keeps_agent_name() -> None:
    err = AgentFailedError("training", "all strategies failed")
    assert err.agent == "training"
    assert str(err) == "all strategies failed"


def test_planner_failed_is_agent_failed() -> None:
    err = PlannerFailedError("planner", "no plan")
    assert isinstance(err, AgentFailedError)
    assert err.agent == "planner"


def test_sanitize_error_uses_class_name_and_first_line() -> None:
    exc = ValueError("first line\nsecret prompt text\nmore")
    assert sanitize_error(exc) == "ValueError: first line"


def test_sanitize_error_without_message() -> None:
    assert sanitize_error(EmptyOutputError()) == "EmptyOutputError: "


def test_sanitize_error_truncates_to_max_len() -> None:
    exc = LLMError("x" * 500)
    result = sanitize_error(exc)
    assert len(result) == 200
    assert result.startswith("LLMError: ")


def test_sanitize_error_custom_max_len() -> None:
    assert sanitize_error(LLMError("abcdef"), max_len=10) == "LLMError: "
    assert len(sanitize_error(LLMError("abcdef"), max_len=5)) == 5
