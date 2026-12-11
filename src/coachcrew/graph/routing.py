"""Routing functions for the conditional edges. They return Send packets or the END marker."""

from typing import Any

from langgraph.constants import END
from langgraph.types import Send

from coachcrew.graph.state import GraphState
from coachcrew.models.plan import SECTIONS


def _payload(state: GraphState, pending_feedback: dict[str, str]) -> dict[str, Any]:
    """The input each worker receives. It is a plain dict, not the full graph state."""
    return {
        "run_id": state.get("run_id", ""),
        "profile": state["profile"],
        "planner_output": state.get("planner_output"),
        "pending_feedback": pending_feedback,
    }


def route_after_planner(state: GraphState) -> list[Send] | str:
    """Stop when the planner failed. Otherwise start all three workers in parallel."""
    if state.get("error"):
        return END
    return [Send(section, _payload(state, {})) for section in SECTIONS]


def route_after_evaluator(state: GraphState) -> list[Send] | str:
    """Revise only the sections the evaluator flagged. Otherwise the run ends."""
    verdict = state.get("verdict")
    if verdict is None or verdict.decision != "revise":
        return END
    pending = state.get("pending_feedback", {})
    return [Send(section, _payload(state, pending)) for section in SECTIONS if section in pending]


def route_after_evaluator_with_approval(state: GraphState) -> list[Send] | str:
    """Like route_after_evaluator, but a finished plan goes to the approval step, not END."""
    result = route_after_evaluator(state)
    return "approval" if result == END else result
