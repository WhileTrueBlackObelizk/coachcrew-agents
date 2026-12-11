"""Exports the compiled graph as a Mermaid diagram (docs/graph.mmd)."""

from pathlib import Path

from coachcrew.config import get_settings
from coachcrew.graph.build import build_graph
from coachcrew.graph.deps import GraphDeps
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient


def export_mermaid(path: str | Path = "docs/graph.mmd") -> str:
    """Write the graph as Mermaid text to `path` and return the text.

    The graph is built with a FakeLLM, so no model or network is needed to draw it.
    """
    deps = GraphDeps(
        runtime=None,
        llm=FakeLLMClient(default=demo_response),
        settings=get_settings(),
    )
    text: str = build_graph(deps).get_graph().draw_mermaid()
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text + "\n", encoding="utf-8")
    return text
