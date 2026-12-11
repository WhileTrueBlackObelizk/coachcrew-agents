"""Client for a local Ollama server (`POST {base_url}/api/chat`, no streaming).

Errors are mapped to the CoachCrew error taxonomy so that retry and fallback logic can
decide what to do without knowing about HTTP.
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


class OllamaClient:
    """`LLMClient` for Ollama. Asks for JSON output with `format: json`."""

    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        http: httpx.AsyncClient | None = None,
        timeout_s: float = 120.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self.model = model
        self._http = http or httpx.AsyncClient(timeout=timeout_s)

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send one chat request and return the answer text and token counts."""
        body: dict[str, Any] = {
            "model": request.model or self.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {"temperature": request.temperature},
        }
        started = time.perf_counter()
        try:
            response = await self._http.post(f"{self._base_url}/api/chat", json=body)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama request timed out") from exc
        except httpx.TransportError as exc:
            raise LLMConnectionError("could not reach Ollama") from exc

        _raise_for_status(response)
        latency_ms = (time.perf_counter() - started) * 1000.0
        return _parse(response, body["model"], latency_ms)


def _raise_for_status(response: httpx.Response) -> None:
    """Map HTTP errors to CoachCrew errors. Provider bodies are never copied into messages."""
    status = response.status_code
    if status == 429:
        raise RateLimitError(f"Ollama answered HTTP {status}")
    if status >= 500:
        raise LLMConnectionError(f"Ollama answered HTTP {status}")
    if status >= 400:
        raise LLMError(f"Ollama answered HTTP {status}")


def _parse(response: httpx.Response, model: str, latency_ms: float) -> LLMResponse:
    """Read `message.content` and the optional token counters from the JSON answer."""
    try:
        data = response.json()
        text = data["message"]["content"]
    except (ValueError, KeyError, TypeError) as exc:
        raise LLMError("Ollama answer has an unexpected shape") from exc
    if not isinstance(text, str):
        raise LLMError("Ollama answer has an unexpected shape")
    return LLMResponse(
        text=text,
        model=model,
        input_tokens=_optional_int(data.get("prompt_eval_count")),
        output_tokens=_optional_int(data.get("eval_count")),
        latency_ms=latency_ms,
    )


def _optional_int(value: object) -> int | None:
    """Return the value if it is an int, otherwise None (counters are optional)."""
    return value if isinstance(value, int) else None
