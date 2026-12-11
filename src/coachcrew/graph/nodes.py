"""Graph nodes: planner, the three workers, aggregator and evaluator.

Each factory closes over `GraphDeps` and returns an async node. A node returns only the keys it
changes; LangGraph merges them into the state using the reducers in `graph/state.py`.
"""

import time
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel

from coachcrew.agents.aggregator import aggregate
from coachcrew.agents.evaluator import evaluate
from coachcrew.agents.judge import run_llm_judge
from coachcrew.agents.nutrition_worker import run_nutrition_worker
from coachcrew.agents.planner import run_planner
from coachcrew.agents.recovery_worker import run_recovery_worker
from coachcrew.agents.training_worker import run_training_worker
from coachcrew.fallbacks import TEMPLATES
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.state import GraphState
from coachcrew.llm.base import LLMClient
from coachcrew.logging_setup import get_logger
from coachcrew.models.plan import Section, SectionSource, WorkerResult
from coachcrew.models.planner import PlannerOutput, WorkerTask
from coachcrew.models.profile import ClientProfile
from coachcrew.models.run_report import AgentRecord, AgentStatus
from coachcrew.models.verdict import JudgeResult
from coachcrew.resilience.errors import sanitize_error
from coachcrew.resilience.runner import AgentOutcome, AgentRuntime, run_agent

NodeFn = Callable[[Any], Awaitable[Any]]  # LangGraph passes the state or a Send payload
logger = get_logger()


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000.0


async def _call_worker(
    section: Section,
    llm: LLMClient,
    profile: ClientProfile,
    task: WorkerTask,
    feedback: str | None,
) -> WorkerResult:
    """Run the worker for one section and wrap its answer in a WorkerResult."""
    if section == "training":
        plan = await run_training_worker(llm, profile, task, feedback)
        return WorkerResult(section=section, source="llm", training=plan)
    if section == "nutrition":
        nutrition = await run_nutrition_worker(llm, profile, task, feedback)
        return WorkerResult(section=section, source="llm", nutrition=nutrition)
    recovery = await run_recovery_worker(llm, profile, task, feedback)
    return WorkerResult(section=section, source="llm", recovery=recovery)


def _as_worker_result(section: Section, value: BaseModel, source: SectionSource) -> WorkerResult:
    """Wrap a plan of one section (model or template answer) in a WorkerResult."""
    fields: dict[str, Any] = {section: value}
    return WorkerResult(section=section, source=source, **fields)


def _template_result(section: Section, profile: ClientProfile) -> WorkerResult:
    """The deterministic template answer for one section."""
    return _as_worker_result(section, TEMPLATES[section](profile), "template")


def _worker_result_from_outcome(
    section: Section, outcome: AgentOutcome[WorkerResult]
) -> WorkerResult:
    """Use the value of a run_agent outcome; the outcome's source says where it came from."""
    if outcome.value is None:
        return WorkerResult(section=section, source="unavailable")
    return outcome.value.model_copy(update={"source": outcome.source})


def make_planner_node(deps: GraphDeps) -> NodeFn:
    """Planner: one LLM call that splits the job into worker tasks."""

    async def planner_node(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        if deps.runtime is not None:
            profile = state["profile"]
            outcome = await run_agent(
                "planner", lambda llm: run_planner(llm, profile), deps.runtime
            )
            if outcome.value is None:
                error = (outcome.record.errors or ["no answer"])[-1]
                return {
                    "error": f"planner failed: {error}",
                    "agent_records": {"planner": outcome.record},
                }
            logger.info("agent_succeeded", agent="planner", attempt=outcome.record.attempts)
            planner_output: PlannerOutput = outcome.value
            return {"planner_output": planner_output, "agent_records": {"planner": outcome.record}}
        try:
            output = await run_planner(deps.llm, state["profile"])
        except Exception as exc:
            error = sanitize_error(exc)
            logger.warning("agent_failed", agent="planner", error=error)
            record = AgentRecord(
                agent="planner",
                status=AgentStatus.FAILED,
                attempts=1,
                duration_ms=_elapsed_ms(started),
                errors=[error],
            )
            return {"error": f"planner failed: {error}", "agent_records": {"planner": record}}
        logger.info("agent_succeeded", agent="planner", attempt=1)
        record = AgentRecord(
            agent="planner",
            status=AgentStatus.OK,
            attempts=1,
            duration_ms=_elapsed_ms(started),
        )
        return {"planner_output": output, "agent_records": {"planner": record}}

    return planner_node


def make_worker_node(section: Section, deps: GraphDeps) -> NodeFn:
    """Worker for one section. Runs in parallel with the other workers (via Send)."""

    async def worker_node(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        feedback = state.get("pending_feedback", {}).get(section)
        if deps.runtime is not None:
            return await _worker_via_runtime(section, deps.runtime, state, feedback)
        try:
            planner_output = state.get("planner_output")
            if planner_output is None:
                raise ValueError("planner output is missing")
            task = planner_output.tasks[section]
            result = await _call_worker(section, deps.llm, state["profile"], task, feedback)
        except Exception as exc:
            error = sanitize_error(exc)
            logger.warning("agent_failed", agent=section, attempt=1, error=error)
            failed = AgentRecord(
                agent=section,
                status=AgentStatus.FAILED,
                attempts=1,
                duration_ms=_elapsed_ms(started),
                errors=[error],
            )
            unavailable = WorkerResult(section=section, source="unavailable")
            return {"worker_results": {section: unavailable}, "agent_records": {section: failed}}
        logger.info("agent_succeeded", agent=section, attempt=1)
        ok = AgentRecord(
            agent=section,
            status=AgentStatus.OK,
            attempts=1,
            duration_ms=_elapsed_ms(started),
        )
        return {"worker_results": {section: result}, "agent_records": {section: ok}}

    return worker_node


async def _worker_via_runtime(
    section: Section,
    runtime: AgentRuntime,
    state: GraphState,
    feedback: str | None,
) -> dict[str, Any]:
    """One worker through run_agent. Templates are the last level."""
    profile = state["profile"]
    planner_output = state.get("planner_output")
    if planner_output is None:
        failed = AgentRecord(
            agent=section,
            status=AgentStatus.FAILED,
            attempts=0,
            errors=["planner output is missing"],
        )
        return {
            "worker_results": {section: WorkerResult(section=section, source="unavailable")},
            "agent_records": {section: failed},
        }
    task = planner_output.tasks[section]
    outcome = await run_agent(
        section,
        lambda llm: _call_worker(section, llm, profile, task, feedback),
        runtime,
        template=lambda: _template_result(section, profile),
    )
    result = _worker_result_from_outcome(section, outcome)
    return {"worker_results": {section: result}, "agent_records": {section: outcome.record}}


def make_aggregator_node(deps: GraphDeps) -> NodeFn:
    """Merge the worker results into one FullPlan. No LLM call."""

    async def aggregator_node(state: GraphState) -> dict[str, Any]:
        plan = aggregate(state["profile"].client_id, state.get("worker_results", {}))
        return {"plan": plan}

    return aggregator_node


async def _judge_or_none(deps: GraphDeps, plan: Any) -> JudgeResult | None:
    """Optional LLM judge. A judge failure is logged and the run goes on without it."""
    if not deps.settings.llm_judge_enabled:
        return None
    try:
        return await run_llm_judge(deps.judge_llm or deps.llm, plan)
    except Exception as exc:
        logger.warning("agent_failed", agent="judge", error=sanitize_error(exc))
        return None


def make_evaluator_node(deps: GraphDeps) -> NodeFn:
    """Deterministic rules (plus optional judge) decide accept, revise or accept with warnings."""

    async def evaluator_node(state: GraphState) -> dict[str, Any]:
        plan = state.get("plan")
        if plan is None:
            return {"error": "evaluator: no plan to check"}
        judge = await _judge_or_none(deps, plan)
        verdict = evaluate(
            plan,
            state["profile"],
            round=state.get("revision_round", 0),
            max_rounds=deps.settings.max_revision_rounds,
            judge=judge,
        )
        logger.info(
            "evaluator_verdict",
            decision=verdict.decision,
            round=verdict.round,
            violations=len(verdict.violations),
        )
        if verdict.decision == "revise":
            logger.info(
                "revision_requested",
                sections=sorted(verdict.feedback),
                round=verdict.round + 1,
            )
            return {
                "verdict": verdict,
                "pending_feedback": verdict.feedback,
                "revision_round": verdict.round + 1,
            }
        return {"verdict": verdict, "pending_feedback": {}}

    return evaluator_node
