"""Settings defaults, env overrides and validation. Independent of any real .env file."""

import pytest
from pydantic import SecretStr, ValidationError

from coachcrew.config import Settings, get_settings


def test_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.llm_provider == "fake"
    assert s.llm_model == "llama3.2:3b"
    assert s.fallback_llm_model == "llama3.2:1b"
    assert s.agent_timeout_seconds == 30.0
    assert s.max_retries == 2
    assert s.max_revision_rounds == 2
    assert s.chaos_enabled is False
    assert s.llm_judge_enabled is False
    assert s.runs_dir == "runs"


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("MAX_RETRIES", "5")
    monkeypatch.setenv("AGENT_TIMEOUT_SECONDS", "0.5")
    s = get_settings()
    assert s.llm_provider == "ollama"
    assert s.max_retries == 5
    assert s.agent_timeout_seconds == 0.5


def test_invalid_max_retries_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_RETRIES", "-1")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_max_revision_rounds_upper_bound() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, max_revision_rounds=6)


def test_timeout_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, agent_timeout_seconds=0)


def test_secrets_are_secret_str_and_hidden_in_repr() -> None:
    s = Settings(_env_file=None, anthropic_api_key="sk-test-123", openai_api_key="sk-other-456")
    assert isinstance(s.anthropic_api_key, SecretStr)
    assert isinstance(s.openai_api_key, SecretStr)
    assert s.anthropic_api_key is not None
    assert s.anthropic_api_key.get_secret_value() == "sk-test-123"
    assert "sk-test-123" not in repr(s)
    assert "sk-other-456" not in repr(s)
