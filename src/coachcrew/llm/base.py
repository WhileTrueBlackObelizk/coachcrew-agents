"""Common request/response types and the LLMClient interface.

Agents only talk to `LLMClient`. Concrete clients (fake, Ollama, API) implement it,
so the rest of the code does not care which provider answers.
"""

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from coachcrew.models.profile import ClientProfile


class LLMRequest(BaseModel):
    """One call to a model. `agent` names the caller (planner, training, ...)."""

    model_config = ConfigDict(extra="forbid")

    agent: str
    system: str
    prompt: str
    model: str | None = None
    temperature: float = 0.2
    attempt: int = 1
    # Only read by the offline demo provider (fake), so its answers fit the client.
    # Real providers ignore it. Agents pass a copy without the free-text notes.
    profile: ClientProfile | None = None


class LLMResponse(BaseModel):
    """The text answer plus basic metadata for the run report."""

    model_config = ConfigDict(extra="forbid")

    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: float = 0.0


@runtime_checkable
class LLMClient(Protocol):
    """Anything with a `name` and an async `complete` method."""

    name: str

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send the request and return the model's answer."""
        ...
