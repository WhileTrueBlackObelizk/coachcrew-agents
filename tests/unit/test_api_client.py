import json
from collections.abc import Callable

import httpx
import pytest

from coachcrew.llm.api_client import AnthropicClient, OpenAIClient
from coachcrew.llm.base import LLMRequest
from coachcrew.resilience.errors import (
    LLMConnectionError,
    LLMError,
    LLMTimeoutError,
    RateLimitError,
)

SECRET = "sk-test-SECRET-123456"
Handler = Callable[[httpx.Request], httpx.Response]
Client = AnthropicClient | OpenAIClient
Maker = Callable[[Handler], Client]


def _req() -> LLMRequest:
    return LLMRequest(agent="training", system="sys", prompt="make a plan", temperature=0.3)


def _anthropic(handler: Handler) -> AnthropicClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return AnthropicClient(SECRET, "claude-test", http=http)


def _openai(handler: Handler) -> OpenAIClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OpenAIClient(SECRET, "gpt-test", http=http)


def _anthropic_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "content": [
                {"type": "text", "text": '{"ok": '},
                {"type": "tool_use", "id": "x"},
                {"type": "text", "text": "true}"},
            ],
            "usage": {"input_tokens": 11, "output_tokens": 22},
        },
    )


def _openai_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"role": "assistant", "content": '{"ok": true}'}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 6},
        },
    )


async def test_anthropic_success_sends_headers_body_and_parses_text() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return _anthropic_ok(request)

    response = await _anthropic(handler).complete(_req())

    assert response.text == '{"ok": true}'
    assert response.model == "claude-test"
    assert response.input_tokens == 11
    assert response.output_tokens == 22
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    headers = seen["headers"]
    assert isinstance(headers, httpx.Headers)
    assert headers["x-api-key"] == SECRET
    assert headers["anthropic-version"] == "2023-06-01"
    assert seen["body"] == {
        "model": "claude-test",
        "max_tokens": 4096,
        "system": "sys",
        "messages": [{"role": "user", "content": "make a plan"}],
        "temperature": 0.3,
    }


async def test_openai_success_sends_headers_body_and_parses_text() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return _openai_ok(request)

    response = await _openai(handler).complete(_req())

    assert response.text == '{"ok": true}'
    assert response.input_tokens == 5
    assert response.output_tokens == 6
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"
    headers = seen["headers"]
    assert isinstance(headers, httpx.Headers)
    assert headers["authorization"] == f"Bearer {SECRET}"
    assert seen["body"] == {
        "model": "gpt-test",
        "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "make a plan"},
        ],
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
    }


@pytest.mark.parametrize(
    "make_client",
    [_anthropic, _openai],
    ids=["anthropic", "openai"],
)
@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(500, text=f"echo {SECRET}"),
        lambda request: httpx.Response(400, text=f"bad key {SECRET}"),
        lambda request: httpx.Response(200, text=f"not json {SECRET}"),
        lambda request: httpx.Response(200, json=["unexpected", SECRET]),
    ],
    ids=["500", "400", "not_json", "wrong_shape"],
)
async def test_api_key_never_appears_in_error_messages(
    make_client: Maker, handler: Handler
) -> None:
    client = make_client(handler)
    with pytest.raises(LLMError) as info:
        await client.complete(_req())
    assert SECRET not in str(info.value)
    assert SECRET not in repr(info.value)


async def test_transport_failures_are_mapped_without_the_key() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"timed out {SECRET}", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"refused {SECRET}", request=request)

    with pytest.raises(LLMTimeoutError) as timed_out:
        await _anthropic(timeout).complete(_req())
    assert SECRET not in str(timed_out.value)

    with pytest.raises(LLMConnectionError) as refused_error:
        await _openai(refused).complete(_req())
    assert SECRET not in str(refused_error.value)


@pytest.mark.parametrize("make_client", [_anthropic, _openai], ids=["anthropic", "openai"])
async def test_429_with_retry_after_header_sets_retry_after(make_client: Maker) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": "7"}, text="slow down")

    client = make_client(handler)
    with pytest.raises(RateLimitError) as info:
        await client.complete(_req())
    assert info.value.retry_after == 7.0


@pytest.mark.parametrize("make_client", [_anthropic, _openai], ids=["anthropic", "openai"])
async def test_429_without_retry_after_leaves_it_none(make_client: Maker) -> None:
    client = make_client(lambda request: httpx.Response(429))
    with pytest.raises(RateLimitError) as info:
        await client.complete(_req())
    assert info.value.retry_after is None
