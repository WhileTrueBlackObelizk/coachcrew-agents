import json
from collections.abc import Callable

import httpx
import pytest

from coachcrew.llm.base import LLMRequest
from coachcrew.llm.ollama_client import OllamaClient
from coachcrew.resilience.errors import (
    LLMConnectionError,
    LLMError,
    LLMTimeoutError,
    RateLimitError,
)

BASE = "http://ollama.test"


def _make(handler_fn: Callable[[httpx.Request], httpx.Response]) -> OllamaClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler_fn))
    return OllamaClient(BASE, "llama3.2:3b", http=http)


def _req(**overrides: object) -> LLMRequest:
    data: dict[str, object] = {"agent": "training", "system": "sys", "prompt": "make a plan"}
    data.update(overrides)
    return LLMRequest.model_validate(data)


async def test_success_parses_text_and_tokens_and_sends_expected_body() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "llama3.2:3b",
                "message": {"role": "assistant", "content": '{"ok": true}'},
                "prompt_eval_count": 12,
                "eval_count": 34,
            },
        )

    client = _make(handler)
    response = await client.complete(_req(temperature=0.5))

    assert response.text == '{"ok": true}'
    assert response.model == "llama3.2:3b"
    assert response.input_tokens == 12
    assert response.output_tokens == 34
    assert response.latency_ms >= 0.0
    assert seen["url"] == f"{BASE}/api/chat"
    assert seen["body"] == {
        "model": "llama3.2:3b",
        "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "make a plan"},
        ],
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.5},
    }


async def test_request_model_overrides_default_and_missing_counters_are_none() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": "{}"}})

    response = await _make(handler).complete(_req(model="llama3.2:1b"))

    assert seen["body"]["model"] == "llama3.2:1b"  # type: ignore[index]
    assert response.model == "llama3.2:1b"
    assert response.input_tokens is None
    assert response.output_tokens is None


async def test_429_becomes_rate_limit_error() -> None:
    client = _make(lambda request: httpx.Response(429, text="slow down"))
    with pytest.raises(RateLimitError):
        await client.complete(_req())


async def test_500_becomes_connection_error() -> None:
    client = _make(lambda request: httpx.Response(500, text="boom"))
    with pytest.raises(LLMConnectionError, match="HTTP 500"):
        await client.complete(_req())


async def test_400_becomes_generic_non_connection_llm_error() -> None:
    client = _make(lambda request: httpx.Response(400, text="bad request"))
    with pytest.raises(LLMError) as info:
        await client.complete(_req())
    assert not isinstance(info.value, LLMConnectionError)
    assert "HTTP 400" in str(info.value)


async def test_timeout_becomes_llm_timeout_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(LLMTimeoutError):
        await _make(handler).complete(_req())


async def test_connect_error_becomes_connection_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMConnectionError):
        await _make(handler).complete(_req())


async def test_unexpected_answer_shape_is_llm_error() -> None:
    client = _make(lambda request: httpx.Response(200, json={"unexpected": 1}))
    with pytest.raises(LLMError, match="unexpected shape"):
        await client.complete(_req())
