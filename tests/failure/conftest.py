"""Fixture for failure tests: graph deps with scripted primary and fallback LLMs and no waiting."""

from collections.abc import Callable

import pytest

from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient, ScriptItem
from coachcrew.resilience.retry import RetryPolicy
from coachcrew.resilience.runner import AgentRuntime


class FakeSleep:
    """Retry waits are recorded but not waited for."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


DepsFactory = Callable[..., GraphDeps]


@pytest.fixture
def make_deps() -> DepsFactory:
    """Return a builder: make_deps(scripts, fallback_scripts=..., timeout=..., max_attempts=...)."""

    def build(
        scripts: dict[str, list[ScriptItem]],
        *,
        fallback_scripts: dict[str, list[ScriptItem]] | None = None,
        timeout: float = 0.05,
        max_attempts: int = 3,
    ) -> GraphDeps:
        primary = FakeLLMClient(scripts=scripts, default=demo_response)
        fallback = FakeLLMClient(scripts=fallback_scripts or {}, default=demo_response)
        runtime = AgentRuntime(
            primary_llm=primary,
            fallback_llm=fallback,
            retry_policy=RetryPolicy(max_attempts=max_attempts, base_delay=0.01, jitter=0.0),
            timeout_seconds=timeout,
            sleep=FakeSleep(),
        )
        return GraphDeps(runtime=runtime, llm=primary, settings=Settings(_env_file=None))

    return build
