from coachcrew.agents.recovery_worker import rest_days_for, run_recovery_worker
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.planner import WorkerTask
from tests.factories import make_profile, make_recovery_plan

VALID = make_recovery_plan().model_dump_json()
TASK = WorkerTask(instructions="Rest days, sleep and mobility.")


def test_rest_days_follow_available_days() -> None:
    assert rest_days_for(make_profile(available_days=3)) == 4
    assert rest_days_for(make_profile(available_days=7)) == 1  # never zero
    assert rest_days_for(make_profile(available_days=1)) == 6


async def test_valid_output_is_parsed() -> None:
    llm = FakeLLMClient(scripts={"recovery": [VALID]})

    plan = await run_recovery_worker(llm, make_profile(available_days=3), TASK)

    assert plan.rest_days_per_week == 2
    assert llm.calls[0].agent == "recovery"
    assert "rest_days_per_week must be 4." in llm.calls[0].prompt


async def test_limitations_need_mobility_routines() -> None:
    llm = FakeLLMClient(scripts={"recovery": [VALID]})

    await run_recovery_worker(llm, make_profile(limitations=["knee", "shoulder"]), TASK)

    assert "include a mobility routine for each limitation: knee, shoulder" in (llm.calls[0].prompt)


async def test_feedback_is_in_prompt() -> None:
    llm = FakeLLMClient(scripts={"recovery": [VALID]})

    await run_recovery_worker(llm, make_profile(), TASK, feedback="Sleep target too high.")

    assert "Reviewer feedback to fix:\nSleep target too high." in llm.calls[0].prompt


async def test_invalid_json_is_repaired_once() -> None:
    llm = FakeLLMClient(scripts={"recovery": ["[]", VALID]})

    plan = await run_recovery_worker(llm, make_profile(), TASK)

    assert plan.sleep_hours_target == 8.0
    assert len(llm.calls) == 2
