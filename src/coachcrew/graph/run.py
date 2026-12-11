"""Runs the pipeline for one client and builds the RunReport."""

import uuid
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict

from coachcrew.graph.build import build_graph
from coachcrew.graph.deps import GraphDeps
from coachcrew.logging_setup import bind_run_id, clear_run_context
from coachcrew.models.plan import SECTIONS, FullPlan
from coachcrew.models.profile import ClientProfile
from coachcrew.models.run_report import AgentStatus, RunReport
from coachcrew.observability.events import log_event

# Worker statuses that mark the whole run as degraded in the report.
DEGRADED_WORKER_STATUSES = {AgentStatus.DEGRADED, AgentStatus.FAILED, AgentStatus.TIMED_OUT}
ALL_WORKERS_FAILED_ERROR = "all workers failed: no plan section could be produced"


def _all_sections_unavailable(plan: FullPlan) -> bool:
    """True when no worker produced any section, neither from the LLM nor from a template."""
    return all(plan.section_sources.get(section) == "unavailable" for section in SECTIONS)


class PipelineResult(BaseModel):
    """The plan (None if the run failed) and the report of the run."""

    model_config = ConfigDict(extra="forbid")

    plan: FullPlan | None
    report: RunReport


async def run_pipeline(
    profile: ClientProfile, deps: GraphDeps, *, run_id: str | None = None
) -> PipelineResult:
    """Run the graph once and summarize the result in a RunReport."""
    run_id = run_id or uuid.uuid4().hex[:12]
    started_at = datetime.now(UTC)
    bind_run_id(run_id)
    try:
        log_event("run_started", client_id=profile.client_id)
        graph = build_graph(deps)
        state = await graph.ainvoke(
            {
                "run_id": run_id,
                "profile": profile,
                "worker_results": {},
                "agent_records": {},
                "revision_round": 0,
                "pending_feedback": {},
                "error": None,
                "plan": None,
                "verdict": None,
            }
        )
        plan: FullPlan | None = state.get("plan")
        error = state.get("error")
        if plan is not None and _all_sections_unavailable(plan):
            # A plan without any section is not useful, so the run fails explicitly.
            plan, error = None, ALL_WORKERS_FAILED_ERROR
        success = plan is not None and error is None
        agents = state.get("agent_records", {})
        worker_degraded = any(
            agents[section].status in DEGRADED_WORKER_STATUSES
            for section in SECTIONS
            if section in agents
        )
        degraded = (plan.degraded if plan is not None else False) or worker_degraded
        report = RunReport(
            run_id=run_id,
            started_at=started_at,
            finished_at=datetime.now(UTC),
            success=success,
            degraded=degraded,
            error=error,
            agents=agents,
            revision_rounds=state.get("revision_round", 0),
            verdict=state.get("verdict"),
            llm_calls=sum(record.attempts for record in agents.values()),
        )
        log_event("run_finished", success=success, degraded=degraded)
        return PipelineResult(plan=plan, report=report)
    finally:
        clear_run_context()
