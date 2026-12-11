"""Dependencies shared by all graph nodes, passed in once when the graph is built."""

from dataclasses import dataclass

from coachcrew.config import Settings
from coachcrew.llm.base import LLMClient
from coachcrew.llm.chaos import ChaosConfig, ChaosLLMClient, load_chaos_config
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


def build_deps(settings: Settings, *, chaos: ChaosConfig | None = None) -> GraphDeps:
    """Build the deps for the configured provider, with retry, timeout and fallback model.

    An enabled chaos config (argument, or the CHAOS_CONFIG file when CHAOS_ENABLED is set)
    wraps the primary client, and the fallback client too if `apply_to_fallback` is set.
    """
    if chaos is None and settings.chaos_enabled and settings.chaos_config:
        chaos = load_chaos_config(settings.chaos_config)
    llm = create_llm_client(settings)
    fallback_llm = create_llm_client(settings, fallback=True)
    if chaos is not None and chaos.enabled:
        llm = ChaosLLMClient(llm, chaos)
        if chaos.apply_to_fallback:
            fallback_llm = ChaosLLMClient(fallback_llm, chaos)
    runtime = AgentRuntime(
        primary_llm=llm,
        fallback_llm=fallback_llm,
        retry_policy=RetryPolicy(max_attempts=settings.max_retries + 1),
        timeout_seconds=settings.agent_timeout_seconds,
        use_circuit_breaker=settings.circuit_breaker_enabled,
    )
    return GraphDeps(runtime=runtime, llm=llm, settings=settings)
