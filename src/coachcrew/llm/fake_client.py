"""Scripted fake LLM for offline tests and the default demo mode.

No network and no cost. A script is a list of answers per agent. Each call takes the next
answer; when the list is used up, the last answer repeats. An `Exception` item is raised
instead of returned.
"""

import asyncio
import time
from collections.abc import Callable

from coachcrew.llm.base import LLMRequest, LLMResponse
from coachcrew.resilience.errors import ConfigurationError

ScriptItem = str | Exception


class FakeLLMClient:
    """In-memory `LLMClient` with scripted answers. Records every request in `calls`."""

    name = "fake"

    def __init__(
        self,
        scripts: dict[str, list[ScriptItem]] | None = None,
        default: Callable[[LLMRequest], str] | None = None,
        latency_s: float = 0.0,
    ) -> None:
        self._scripts: dict[str, list[ScriptItem]] = dict(scripts or {})
        self._default = default
        self._latency_s = latency_s
        self._positions: dict[str, int] = {}
        self.calls: list[LLMRequest] = []

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Return the next scripted answer for `request.agent`, or the default answer."""
        self.calls.append(request)
        started = time.perf_counter()
        if self._latency_s > 0:
            await asyncio.sleep(self._latency_s)
        text = self._next_text(request)
        latency_ms = (time.perf_counter() - started) * 1000.0
        return LLMResponse(text=text, model="fake", latency_ms=latency_ms)

    def _next_text(self, request: LLMRequest) -> str:
        script = self._scripts.get(request.agent)
        if script:
            position = self._positions.get(request.agent, 0)
            self._positions[request.agent] = position + 1
            item = script[min(position, len(script) - 1)]
            if isinstance(item, Exception):
                raise item
            return item
        if self._default is None:
            raise ConfigurationError(f"no script or default answer for agent '{request.agent}'")
        return self._default(request)
