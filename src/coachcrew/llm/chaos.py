"""Fault injection for the LLM layer.

`ChaosLLMClient` wraps any `LLMClient` (decorator pattern). For agents listed in the config it
sometimes answers with a fault instead of calling the real client. Agents, graph and resilience
code do not know that chaos is active.
"""

import asyncio
from typing import Literal

from pydantic import BaseModel, ConfigDict

from coachcrew.llm.base import LLMClient, LLMRequest, LLMResponse
from coachcrew.logging_setup import get_logger
from coachcrew.resilience.errors import LLMTimeoutError, RateLimitError

logger = get_logger()

FaultType = Literal[
    "timeout", "exception", "rate_limit", "invalid_json", "schema_violation", "empty", "slow"
]


class AgentChaos(BaseModel):
    """Fault settings for one agent."""

    model_config = ConfigDict(extra="forbid")

    fault: FaultType
    probability: float = 1.0
    fail_first_n: int | None = None
    delay_seconds: float = 2.0


class ChaosConfig(BaseModel):
    """Which agents get which faults. `hang_seconds` is how long a `timeout` fault blocks."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    seed: int = 42
    hang_seconds: float = 3600.0
    apply_to_fallback: bool = False
    agents: dict[str, AgentChaos] = {}


class ChaosLLMClient:
    """Wraps an `LLMClient` and injects the configured faults."""

    def __init__(self, inner: LLMClient, config: ChaosConfig) -> None:
        self._inner = inner
        self._config = config
        self._calls: dict[str, int] = {}
        self.name = f"chaos({inner.name})"
        self.injected: list[tuple[str, int, FaultType]] = []

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Inject the configured fault for this agent, or pass the call to the inner client."""
        agent = request.agent
        if not self._config.enabled or agent not in self._config.agents:
            return await self._inner.complete(request)

        call_number = self._calls.get(agent, 0) + 1
        self._calls[agent] = call_number
        spec = self._config.agents[agent]
        self.injected.append((agent, call_number, spec.fault))
        logger.warning(
            "chaos_fault_injected", agent=agent, fault=spec.fault, call_number=call_number
        )
        return await self._apply(spec, request)

    async def _apply(self, spec: AgentChaos, request: LLMRequest) -> LLMResponse:
        """Carry out one injected fault and return or raise the result."""
        if spec.fault == "timeout":
            await asyncio.sleep(self._config.hang_seconds)
            raise LLMTimeoutError("chaos: timed out")
        if spec.fault == "exception":
            # Not retryable on purpose: the agent goes straight to the fallback model.
            raise RuntimeError("chaos: injected crash")
        if spec.fault == "rate_limit":
            raise RateLimitError("chaos: rate limited", retry_after=None)
        if spec.fault == "invalid_json":
            return _fake_answer("chaos: this is not json {")
        if spec.fault == "schema_violation":
            return _fake_answer('{"chaos": "schema violation"}')
        if spec.fault == "empty":
            return _fake_answer("")
        # slow: answer late, but with the real client's text (succeeds below the timeout)
        await asyncio.sleep(spec.delay_seconds)
        return await self._inner.complete(request)


def _fake_answer(text: str) -> LLMResponse:
    """A response with a faulty text, so the normal parsing code has to deal with it."""
    return LLMResponse(text=text, model="chaos")
