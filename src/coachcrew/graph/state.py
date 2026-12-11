"""Typed graph state and the reducers that merge parallel worker results."""

from typing import Annotated, Any, TypedDict

from coachcrew.graph.approval import ApprovalDecision
from coachcrew.models.plan import FullPlan, WorkerResult
from coachcrew.models.planner import PlannerOutput
from coachcrew.models.profile import ClientProfile
from coachcrew.models.run_report import AgentRecord
from coachcrew.models.verdict import EvaluatorVerdict


def merge_dicts(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    """Combine two partial updates. On a shared key the right (newer) value wins."""
    merged: dict[str, Any] = dict(left or {})
    merged.update(right or {})
    return merged


def merge_records(
    left: dict[str, AgentRecord] | None, right: dict[str, AgentRecord] | None
) -> dict[str, AgentRecord]:
    """Combine agent records. Same agent: attempts and duration add up, errors are concatenated."""
    merged: dict[str, AgentRecord] = dict(left or {})
    for key, new in (right or {}).items():
        old = merged.get(key)
        if old is None:
            merged[key] = new
            continue
        merged[key] = AgentRecord(
            agent=new.agent,
            status=new.status,
            attempts=old.attempts + new.attempts,
            duration_ms=old.duration_ms + new.duration_ms,
            errors=[*old.errors, *new.errors],
            fallback_level=new.fallback_level,
        )
    return merged


class GraphState(TypedDict, total=False):
    """Everything the nodes read and write. Parallel workers write to different keys."""

    run_id: str
    profile: ClientProfile
    planner_output: PlannerOutput | None
    worker_results: Annotated[dict[str, WorkerResult], merge_dicts]
    agent_records: Annotated[dict[str, AgentRecord], merge_records]
    plan: FullPlan | None
    verdict: EvaluatorVerdict | None
    revision_round: int
    pending_feedback: dict[str, str]  # section -> feedback for the next revision round
    error: str | None
    approval: ApprovalDecision | None  # set only when the graph is built with_approval=True
