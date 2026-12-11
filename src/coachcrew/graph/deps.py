"""Dependencies shared by all graph nodes, passed in once when the graph is built."""

from dataclasses import dataclass

from coachcrew.config import Settings
from coachcrew.llm.base import LLMClient
from coachcrew.llm.factory import create_llm_client
from coachcrew.resilience.retry import RetryPolicy
from coachcrew.resilience.runner import AgentRuntime


@dataclass
class GraphDeps:
    """LLM clients, settings and the shared agent runtime. `runtime=None` calls the LLM directly."""

    runtime: AgentRuntime | None
    llm: LLMClient
    settings: Settings
    judge_llm: LLMClient | None = None


def build_deps(settings: Settings) -> GraphDeps:
    """Build the deps for the configured provider, with retry, timeout and fallback model."""
    llm = create_llm_client(settings)
    runtime = AgentRuntime(
        primary_llm=llm,
        fallback_llm=create_llm_client(settings, fallback=True),
        retry_policy=RetryPolicy(max_attempts=settings.max_retries + 1),
        timeout_seconds=settings.agent_timeout_seconds,
    )
    return GraphDeps(runtime=runtime, llm=llm, settings=settings)
