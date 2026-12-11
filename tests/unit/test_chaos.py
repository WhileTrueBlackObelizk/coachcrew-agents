import pytest

from coachcrew.llm.base import LLMRequest
from coachcrew.llm.chaos import AgentChaos, ChaosConfig, ChaosLLMClient, FaultType
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.resilience.errors import LLMTimeoutError, RateLimitError


def _request(agent: str = "training") -> LLMRequest:
    return LLMRequest(agent=agent, system="sys", prompt="prompt")


def _client(
    fault: FaultType, *, enabled: bool = True, hang_seconds: float = 3600.0
) -> ChaosLLMClient:
    config = ChaosConfig(
        enabled=enabled,
        hang_seconds=hang_seconds,
        agents={"training": AgentChaos(fault=fault)},
    )
    return ChaosLLMClient(FakeLLMClient(default=lambda _: "ok"), config)


async def test_timeout_fault_raises_timeout_error() -> None:
    client = _client("timeout", hang_seconds=0.01)

    with pytest.raises(LLMTimeoutError):
        await client.complete(_request())


async def test_exception_fault_raises_runtime_error() -> None:
    client = _client("exception")

    with pytest.raises(RuntimeError, match="injected crash"):
        await client.complete(_request())


async def test_rate_limit_fault_raises_rate_limit_error() -> None:
    client = _client("rate_limit")

    with pytest.raises(RateLimitError) as info:
        await client.complete(_request())
    assert info.value.retry_after is None


async def test_unconfigured_agent_passes_through() -> None:
    client = _client("exception")

    response = await client.complete(_request("nutrition"))

    assert response.text == "ok"
    assert client.injected == []


async def test_disabled_config_passes_through() -> None:
    client = _client("exception", enabled=False)

    response = await client.complete(_request())

    assert response.text == "ok"
    assert client.injected == []


async def test_injected_fault_is_recorded() -> None:
    client = _client("exception")

    with pytest.raises(RuntimeError):
        await client.complete(_request())

    assert client.injected == [("training", 1, "exception")]
    assert client.name == "chaos(fake)"
