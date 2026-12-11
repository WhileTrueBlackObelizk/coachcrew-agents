"""Application settings loaded from environment variables and an optional .env file."""

from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime settings. Field names map to upper-case env vars (e.g. LLM_PROVIDER)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_provider: Literal["fake", "ollama", "anthropic", "openai"] = "fake"
    llm_model: str = "llama3.2:3b"
    fallback_llm_model: str = "llama3.2:1b"
    ollama_base_url: str = "http://localhost:11434"
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    chaos_enabled: bool = False
    chaos_config: str | None = None  # path to YAML
    agent_timeout_seconds: float = Field(default=30.0, gt=0)
    # retries AFTER the first attempt -> max_attempts = max_retries + 1
    max_retries: int = Field(default=2, ge=0, le=10)
    max_revision_rounds: int = Field(default=2, ge=0, le=5)
    llm_judge_enabled: bool = False
    # per-agent circuit breaker (off by default; see docs/FAILURE_HANDLING.md)
    circuit_breaker_enabled: bool = False
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    log_level: str = "INFO"
    runs_dir: str = "runs"


def get_settings() -> Settings:
    """Return a fresh Settings instance (no global cache, so tests can override env)."""
    return Settings()
