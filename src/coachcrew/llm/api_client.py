"""Clients for the Anthropic and OpenAI HTTP APIs (optional, selected via LLM_PROVIDER).

Plain httpx instead of provider SDKs: fewer dependencies, one error mapping, and easy tests
with `httpx.MockTransport`. The API key only goes into a request header. It never appears in
error messages, because errors name the provider and the HTTP status only.
"""

import time
from typing import Any

import httpx

from coachcrew.llm.base import LLMRequest, LLMResponse
from coachcrew.resilience.errors import (
    LLMConnectionError,
    LLMError,
    LLMTimeoutError,
    RateLimitError,
)

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
ANTHROPIC_MAX_TOKENS = 4096
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_TIMEOUT_S = 120.0


class AnthropicClient:
    """`LLMClient` for the Anthropic Messages API."""

    name = "anthropic"

    def __init__(
        self,
        api_key: str,
        model: str,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self.model = model
        self._http = http or httpx.AsyncClient(timeout=DEFAULT_TIMEOUT_S)

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send one message request and return the text blocks and token usage."""
        model = request.model or self.model
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        }
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": ANTHROPIC_MAX_TOKENS,
            "system": request.system,
            "messages": [{"role": "user", "content": request.prompt}],
            "temperature": request.temperature,
        }
        started = time.perf_counter()
        data = await _post_json(self._http, ANTHROPIC_URL, headers, body, "Anthropic")
        latency_ms = (time.perf_counter() - started) * 1000.0
        usage = data.get("usage")
        return LLMResponse(
            text=_anthropic_text(data),
            model=model,
            input_tokens=_count(usage, "input_tokens"),
            output_tokens=_count(usage, "output_tokens"),
            latency_ms=latency_ms,
        )


class OpenAIClient:
    """`LLMClient` for the OpenAI Chat Completions API (JSON object mode)."""

    name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self.model = model
        self._http = http or httpx.AsyncClient(timeout=DEFAULT_TIMEOUT_S)

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send one chat request and return the message content and token usage."""
        model = request.model or self.model
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "content-type": "application/json",
        }
        body: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
            "temperature": request.temperature,
            "response_format": {"type": "json_object"},
        }
        started = time.perf_counter()
        data = await _post_json(self._http, OPENAI_URL, headers, body, "OpenAI")
        latency_ms = (time.perf_counter() - started) * 1000.0
        usage = data.get("usage")
        return LLMResponse(
            text=_openai_text(data),
            model=model,
            input_tokens=_count(usage, "prompt_tokens"),
            output_tokens=_count(usage, "completion_tokens"),
            latency_ms=latency_ms,
        )


async def _post_json(
    http: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    provider: str,
) -> dict[str, Any]:
    """POST the body and return the parsed JSON object. Maps every failure to a CoachCrew error."""
    try:
        response = await http.post(url, headers=headers, json=body)
    except httpx.TimeoutException as exc:
        raise LLMTimeoutError(f"{provider} request timed out") from exc
    except httpx.TransportError as exc:
        raise LLMConnectionError(f"could not reach {provider}") from exc

    _raise_for_status(response, provider)
    try:
        data = response.json()
    except ValueError as exc:
        raise LLMError(f"{provider} answer is not JSON") from exc
    if not isinstance(data, dict):
        raise LLMError(f"{provider} answer has an unexpected shape")
    return data


def _raise_for_status(response: httpx.Response, provider: str) -> None:
    """Map HTTP status codes to CoachCrew errors. Provider bodies are never copied."""
    status = response.status_code
    if status == 429:
        raise RateLimitError(
            f"{provider} answered HTTP 429",
            retry_after=_retry_after(response),
        )
    if status >= 500:
        raise LLMConnectionError(f"{provider} answered HTTP {status}")
    if status >= 400:
        raise LLMError(f"{provider} answered HTTP {status}")


def _retry_after(response: httpx.Response) -> float | None:
    """Read the `retry-after` header as seconds. HTTP-date values are ignored (None)."""
    raw = response.headers.get("retry-after")
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _anthropic_text(data: dict[str, Any]) -> str:
    """Join the `text` blocks of an Anthropic answer. Other block types are skipped."""
    content = data.get("content")
    if not isinstance(content, list):
        raise LLMError("Anthropic answer has an unexpected shape")
    return "".join(
        block.get("text", "")
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    )


def _openai_text(data: dict[str, Any]) -> str:
    """Return `choices[0].message.content` of an OpenAI answer."""
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("OpenAI answer has an unexpected shape") from exc
    if not isinstance(text, str):
        raise LLMError("OpenAI answer has an unexpected shape")
    return text


def _count(usage: object, key: str) -> int | None:
    """Read one token counter from a `usage` object. Missing or odd values give None."""
    if not isinstance(usage, dict):
        return None
    value = usage.get(key)
    return value if isinstance(value, int) else None
