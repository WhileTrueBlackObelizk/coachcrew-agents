"""Human approval step: pauses the graph with interrupt() until a reviewer answers."""

from typing import TYPE_CHECKING, Any

from langgraph.types import interrupt
from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from coachcrew.graph.state import GraphState


class ApprovalDecision(BaseModel):
    """The reviewer's answer. It is sent back to the graph with Command(resume=...)."""

    model_config = ConfigDict(extra="forbid")

    approved: bool
    reviewer: str = "trainer"
    comment: str = ""


async def approval_node(state: "GraphState") -> dict[str, Any]:
    """Show the plan to the reviewer and wait for the decision.

    The node has no side effects before interrupt(), so the resume re-runs it safely.
    A plan that does not exist (for example after a planner failure) is not reviewed.
    """
    plan = state.get("plan")
    if plan is None:
        return {}
    verdict = state.get("verdict")
    answer = interrupt(
        {
            "plan": plan.model_dump(mode="json"),
            "verdict": verdict.model_dump(mode="json") if verdict is not None else None,
        }
    )
    decision = ApprovalDecision.model_validate(answer)
    if decision.approved:
        return {"approval": decision}
    return {"approval": decision, "error": f"plan rejected by reviewer: {decision.comment}"}
