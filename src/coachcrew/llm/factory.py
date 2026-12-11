"""Create the LLM client selected by settings (`LLM_PROVIDER`)."""

from pydantic import SecretStr

from coachcrew.config import Settings
from coachcrew.llm.api_client import AnthropicClient, OpenAIClient
from coachcrew.llm.base import LLMClient
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.llm.ollama_client import OllamaClient
from coachcrew.resilience.errors import ConfigurationError


def create_llm_client(settings: Settings, *, fallback: bool = False) -> LLMClient:
    """Return the client for the configured provider.

    `fallback=True` uses `fallback_llm_model` (the smaller model) instead of `llm_model`.
    """
    model = settings.fallback_llm_model if fallback else settings.llm_model
    provider = settings.llm_provider
    if provider == "fake":
        return FakeLLMClient(default=demo_response)
    if provider == "ollama":
        return OllamaClient(settings.ollama_base_url, model)
    if provider == "anthropic":
        return AnthropicClient(_require_key(settings.anthropic_api_key, "ANTHROPIC"), model)
    return OpenAIClient(_require_key(settings.openai_api_key, "OPENAI"), model)


def _require_key(secret: SecretStr | None, provider_name: str) -> str:
    """Return the API key, or fail with a configuration error that names only the variable."""
    value = secret.get_secret_value() if secret is not None else ""
    if not value:
        raise ConfigurationError(f"{provider_name}_API_KEY is not set")
    return value
