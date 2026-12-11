"""Optional LangSmith tracing: off by default, env vars set only when fully configured."""

import os

import pytest
from pydantic import SecretStr

from coachcrew.config import Settings
from coachcrew.observability.tracing import configure_tracing


@pytest.fixture(autouse=True)
def _clean_tracing_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set then delete both variables, so monkeypatch restores the original state afterwards."""
    for name in ("LANGSMITH_TRACING", "LANGSMITH_API_KEY"):
        monkeypatch.setenv(name, "placeholder")
        monkeypatch.delenv(name)


def _settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # type: ignore[arg-type]


def test_tracing_is_off_by_default() -> None:
    assert configure_tracing(_settings()) is False
    assert "LANGSMITH_TRACING" not in os.environ


def test_flag_without_key_returns_false_and_sets_nothing() -> None:
    assert configure_tracing(_settings(langsmith_tracing=True)) is False
    assert "LANGSMITH_TRACING" not in os.environ
    assert "LANGSMITH_API_KEY" not in os.environ


def test_flag_with_blank_key_is_treated_as_no_key() -> None:
    settings = _settings(langsmith_tracing=True, langsmith_api_key=SecretStr("   "))
    assert configure_tracing(settings) is False


def test_flag_with_key_sets_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(langsmith_tracing=True, langsmith_api_key=SecretStr("ls-test-key"))
    assert configure_tracing(settings) is True
    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_API_KEY"] == "ls-test-key"
