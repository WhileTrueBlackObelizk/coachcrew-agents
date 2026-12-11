import pytest

from coachcrew.llm.base import LLMClient, LLMRequest
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.resilience.errors import ConfigurationError, LLMConnectionError


def _req(agent: str, prompt: str = "p") -> LLMRequest:
    return LLMRequest(agent=agent, system="s", prompt=prompt)


async def test_scripted_answers_in_order_then_last_repeats() -> None:
    client = FakeLLMClient(scripts={"planner": ["first", "second"]})
    assert (await client.complete(_req("planner"))).text == "first"
    assert (await client.complete(_req("planner"))).text == "second"
    assert (await client.complete(_req("planner"))).text == "second"


async def test_positions_are_per_agent() -> None:
    client = FakeLLMClient(scripts={"planner": ["p1", "p2"], "training": ["t1"]})
    assert (await client.complete(_req("training"))).text == "t1"
    assert (await client.complete(_req("planner"))).text == "p1"
    assert (await client.complete(_req("training"))).text == "t1"


async def test_exception_item_is_raised() -> None:
    client = FakeLLMClient(scripts={"training": [LLMConnectionError("down"), "ok"]})
    with pytest.raises(LLMConnectionError, match="down"):
        await client.complete(_req("training"))
    assert (await client.complete(_req("training"))).text == "ok"


async def test_default_function_used_when_no_script() -> None:
    client = FakeLLMClient(default=lambda r: f"answer for {r.agent}")
    response = await client.complete(_req("nutrition"))
    assert response.text == "answer for nutrition"
    assert response.model == "fake"
    assert response.latency_ms >= 0.0


async def test_script_takes_precedence_over_default() -> None:
    client = FakeLLMClient(scripts={"recovery": ["scripted"]}, default=lambda _r: "default")
    assert (await client.complete(_req("recovery"))).text == "scripted"


async def test_missing_script_without_default_is_configuration_error() -> None:
    client = FakeLLMClient(scripts={"planner": ["x"]})
    with pytest.raises(ConfigurationError):
        await client.complete(_req("training"))


async def test_calls_are_recorded_in_order() -> None:
    client = FakeLLMClient(default=lambda r: r.prompt)
    await client.complete(_req("planner", "one"))
    await client.complete(_req("training", "two"))
    assert [c.prompt for c in client.calls] == ["one", "two"]
    assert [c.agent for c in client.calls] == ["planner", "training"]


async def test_failed_call_is_still_recorded() -> None:
    client = FakeLLMClient(scripts={"planner": [LLMConnectionError("x")]})
    with pytest.raises(LLMConnectionError):
        await client.complete(_req("planner"))
    assert len(client.calls) == 1


async def test_fake_client_satisfies_protocol() -> None:
    assert isinstance(FakeLLMClient(), LLMClient)
    assert FakeLLMClient.name == "fake"


async def test_latency_is_applied_and_measured() -> None:
    client = FakeLLMClient(default=lambda _r: "x", latency_s=0.01)
    response = await client.complete(_req("planner"))
    assert response.latency_ms >= 5.0
