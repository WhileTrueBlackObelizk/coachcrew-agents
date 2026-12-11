"""Dependencies shared by all graph nodes, passed in once when the graph is built."""

from dataclasses import dataclass
from typing import Any

from coachcrew.config import Settings
from coachcrew.llm.base import LLMClient


@dataclass
class GraphDeps:
    """LLM clients and settings. `runtime` (retry, timeout, fallback) is added in WP13."""

    runtime: Any | None  # becomes AgentRuntime | None in WP13
    llm: LLMClient
    settings: Settings
    judge_llm: LLMClient | None = None
