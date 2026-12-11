import time

import pytest
from pydantic import BaseModel

from coachcrew.llm.base import LLMRequest
from coachcrew.llm.chaos import AgentChaos, ChaosConfig, ChaosLLMClient, FaultType
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.llm.structured import complete_structured
from coachcrew.resilience.errors import (
    EmptyOutputError,
    InvalidOutputError,
    LLMTimeoutError,
    RateLimitError,
    SchemaValidationError,
)


class Demo(BaseModel):
    name: str


def _request(agent: str = "training") -> LLMRequest:
    return LLMRequest(agent=agent, system="sys", prompt="prompt")


def _client(
    fault: FaultType,
    *,
    enabled: bool = True,
    hang_seconds: float = 3600.0,
    delay_seconds: float = 2.0,
) -> ChaosLLMClient:
    config = ChaosConfig(
        enabled=enabled,
        hang_seconds=hang_seconds,
        agents={"training": AgentChaos(fault=fault, delay_seconds=delay_seconds)},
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


@pytest.mark.parametrize(
    ("fault", "text"),
    [
        ("invalid_json", "chaos: this is not json {"),
        ("schema_violation", '{"chaos": "schema violation"}'),
        ("empty", ""),
    ],
)
async def test_text_faults_return_documented_text(fault: FaultType, text: str) -> None:
    client = _client(fault)

    response = await client.complete(_request())

    assert response.text == text


async def test_invalid_json_fault_fails_structured_output() -> None:
    client = _client("invalid_json")

    with pytest.raises(InvalidOutputError) as info:
        await complete_structured(client, _request(), Demo)

    assert not isinstance(info.value, SchemaValidationError)


async def test_schema_violation_fault_fails_structured_output() -> None:
    client = _client("schema_violation")

    with pytest.raises(SchemaValidationError):
        await complete_structured(client, _request(), Demo)


async def test_empty_fault_fails_structured_output() -> None:
    client = _client("empty")

    with pytest.raises(EmptyOutputError):
        await complete_structured(client, _request(), Demo)


async def test_slow_fault_adds_latency_and_returns_inner_answer() -> None:
    client = _client("slow", delay_seconds=0.02)

    started = time.perf_counter()
    response = await client.complete(_request())
    elapsed = time.perf_counter() - started

    assert response.text == "ok"
    assert elapsed >= 0.015
