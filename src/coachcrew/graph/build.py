"""Builds the compiled LangGraph: planner -> workers (parallel) -> aggregator -> evaluator."""

from typing import Any

from langgraph.constants import END, START
from langgraph.graph import StateGraph

from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.nodes import (
    NodeFn,
    make_aggregator_node,
    make_evaluator_node,
    make_planner_node,
    make_worker_node,
)
from coachcrew.graph.routing import route_after_evaluator, route_after_planner
from coachcrew.graph.state import GraphState
from coachcrew.models.plan import SECTIONS


def _as_lang_node(fn: NodeFn) -> Any:
    """LangGraph's add_node overloads reject our loosely typed async nodes; at runtime they work."""
    return fn


def build_graph(
    deps: GraphDeps, *, with_approval: bool = False, checkpointer: Any | None = None
) -> Any:
    """Return the compiled graph. The approval step comes in WP18."""
    if with_approval:
        raise NotImplementedError("human approval is added in WP18")

    builder = StateGraph(GraphState)
    builder.add_node("planner", _as_lang_node(make_planner_node(deps)))
    for section in SECTIONS:
        builder.add_node(section, _as_lang_node(make_worker_node(section, deps)))
    builder.add_node("aggregator", _as_lang_node(make_aggregator_node(deps)))
    builder.add_node("evaluator", _as_lang_node(make_evaluator_node(deps)))

    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", route_after_planner, [*SECTIONS, END])
    # One edge per worker: the aggregator runs after whichever workers ran in this step.
    for section in SECTIONS:
        builder.add_edge(section, "aggregator")
    builder.add_edge("aggregator", "evaluator")
    # Revision loop: flagged sections go back to their worker, then through the aggregator again.
    builder.add_conditional_edges("evaluator", route_after_evaluator, [*SECTIONS, END])
    return builder.compile(checkpointer=checkpointer)
