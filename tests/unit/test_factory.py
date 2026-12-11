import pytest

from coachcrew.config import Settings
from coachcrew.llm.api_client import AnthropicClient, OpenAIClient
from coachcrew.llm.base import LLMRequest
from coachcrew.llm.demo import demo_response
from coachcrew.llm.factory import create_llm_client
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.llm.ollama_client import OllamaClient
from coachcrew.models.plan import NutritionPlan, RecoveryPlan, TrainingPlan
from coachcrew.models.planner import PlannerOutput
from coachcrew.models.verdict import JudgeResult
from coachcrew.resilience.errors import ConfigurationError


def _settings(**overrides: object) -> Settings:
    # _env_file=None keeps a local .env from changing the test result.
    return Settings(_env_file=None, **overrides)  # type: ignore[arg-type]


def test_fake_provider_returns_fake_client_with_demo_answers() -> None:
    client = create_llm_client(_settings(llm_provider="fake"))
    assert isinstance(client, FakeLLMClient)
    assert client.name == "fake"


def test_ollama_provider_uses_base_url_and_model() -> None:
    client = create_llm_client(
        _settings(llm_provider="ollama", ollama_base_url="http://ollama.local:9999", llm_model="m1")
    )
    assert isinstance(client, OllamaClient)
    assert client.name == "ollama"
    assert client.model == "m1"


def test_fallback_flag_selects_the_fallback_model() -> None:
    settings = _settings(llm_provider="ollama", llm_model="big", fallback_llm_model="small")
    assert create_llm_client(settings).model == "big"  # type: ignore[attr-defined]
    assert create_llm_client(settings, fallback=True).model == "small"  # type: ignore[attr-defined]


def test_anthropic_provider_with_key() -> None:
    client = create_llm_client(
        _settings(llm_provider="anthropic", anthropic_api_key="sk-ant-test", llm_model="claude-x")
    )
    assert isinstance(client, AnthropicClient)
    assert client.name == "anthropic"
    assert client.model == "claude-x"


def test_openai_provider_with_key() -> None:
    client = create_llm_client(_settings(llm_provider="openai", openai_api_key="sk-oa-test"))
    assert isinstance(client, OpenAIClient)
    assert client.name == "openai"


@pytest.mark.parametrize(
    ("provider", "message"),
    [
        ("anthropic", "ANTHROPIC_API_KEY is not set"),
        ("openai", "OPENAI_API_KEY is not set"),
    ],
)
def test_api_provider_without_key_is_a_configuration_error(provider: str, message: str) -> None:
    with pytest.raises(ConfigurationError) as info:
        create_llm_client(_settings(llm_provider=provider))
    assert str(info.value) == message


def test_empty_key_counts_as_missing() -> None:
    with pytest.raises(ConfigurationError, match="ANTHROPIC_API_KEY is not set"):
        create_llm_client(_settings(llm_provider="anthropic", anthropic_api_key=""))


@pytest.mark.parametrize(
    ("agent", "model"),
    [
        ("planner", PlannerOutput),
        ("training", TrainingPlan),
        ("nutrition", NutritionPlan),
        ("recovery", RecoveryPlan),
        ("judge", JudgeResult),
    ],
)
def test_demo_answers_validate_against_their_models(agent: str, model: type) -> None:
    text = demo_response(LLMRequest(agent=agent, system="s", prompt="p"))
    model.model_validate_json(text)  # type: ignore[attr-defined]


def test_demo_training_plan_has_four_weeks_of_seven_days() -> None:
    text = demo_response(LLMRequest(agent="training", system="s", prompt="p"))
    plan = TrainingPlan.model_validate_json(text)
    assert len(plan.weeks) == 4
    assert all(len(week.days) == 7 for week in plan.weeks)


def test_demo_unknown_agent_is_a_configuration_error() -> None:
    with pytest.raises(ConfigurationError):
        demo_response(LLMRequest(agent="unknown", system="s", prompt="p"))


def test_demo_response_uses_profile_from_request() -> None:
    from coachcrew.llm.base import LLMRequest
    from coachcrew.llm.demo import demo_response
    from coachcrew.models.plan import TrainingPlan
    from tests.factories import make_profile

    profile = make_profile(available_days=5, limitations=["knee"])
    request = LLMRequest(agent="training", system="s", prompt="p", profile=profile)
    plan = TrainingPlan.model_validate_json(demo_response(request))
    training_days = [d for d in plan.weeks[0].days if not d.is_rest_day]
    assert len(training_days) == 5
    tags = {t for d in training_days for e in d.exercises for t in e.tags}
    assert "knee_load_high" not in tags
