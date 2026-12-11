"""Agents wired by hand: planner, three workers, aggregator, evaluator. Offline, with FakeLLM."""

import asyncio

from coachcrew.agents.aggregator import aggregate
from coachcrew.agents.evaluator import evaluate
from coachcrew.agents.nutrition_worker import run_nutrition_worker
from coachcrew.agents.planner import run_planner
from coachcrew.agents.recovery_worker import run_recovery_worker
from coachcrew.agents.training_worker import run_training_worker
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.plan import WorkerResult
from coachcrew.models.planner import PlannerOutput
from coachcrew.models.profile import ClientProfile
from tests.factories import make_profile, make_training_plan


async def _run_workers(
    llm: FakeLLMClient, profile: ClientProfile, planner_output: PlannerOutput
) -> dict[str, WorkerResult]:
    """Run the three workers in parallel and wrap each answer as an LLM result."""
    training, nutrition, recovery = await asyncio.gather(
        run_training_worker(llm, profile, planner_output.tasks["training"]),
        run_nutrition_worker(llm, profile, planner_output.tasks["nutrition"]),
        run_recovery_worker(llm, profile, planner_output.tasks["recovery"]),
    )
    return {
        "training": WorkerResult(section="training", source="llm", training=training),
        "nutrition": WorkerResult(section="nutrition", source="llm", nutrition=nutrition),
        "recovery": WorkerResult(section="recovery", source="llm", recovery=recovery),
    }


async def test_demo_answers_pass_the_whole_chain() -> None:
    profile = make_profile()
    llm = FakeLLMClient(default=demo_response)

    planner_output = await run_planner(llm, profile)
    results = await _run_workers(llm, profile, planner_output)
    plan = aggregate(profile.client_id, results)
    verdict = evaluate(plan, profile, round=0, max_rounds=2)

    assert verdict.decision == "accepted"
    assert plan.degraded is False
    assert len(llm.calls) == 4  # planner + three workers


async def test_rule_violation_in_one_worker_targets_only_that_section() -> None:
    profile = make_profile(available_days=3)
    too_many_days = make_training_plan(training_days_per_week=4).model_dump_json()
    llm = FakeLLMClient(default=demo_response, scripts={"training": [too_many_days]})

    planner_output = await run_planner(llm, profile)
    results = await _run_workers(llm, profile, planner_output)
    plan = aggregate(profile.client_id, results)
    verdict = evaluate(plan, profile, round=0, max_rounds=2)

    assert verdict.decision == "revise"
    assert set(verdict.feedback) == {"training"}
    assert len(llm.calls) == 4
