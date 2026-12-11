from coachcrew.agents.training_worker import run_training_worker
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.planner import WorkerTask
from tests.factories import make_profile, make_training_plan

VALID = make_training_plan(training_days_per_week=3).model_dump_json()
TASK = WorkerTask(instructions="Full body, 3 days.", constraints=["no jumping"])


async def test_valid_output_is_parsed() -> None:
    llm = FakeLLMClient(scripts={"training": [VALID]})

    plan = await run_training_worker(llm, make_profile(), TASK)

    assert len(plan.weeks) == 4
    assert llm.calls[0].agent == "training"
    assert "Full body, 3 days." in llm.calls[0].prompt
    assert "no jumping" in llm.calls[0].prompt
    assert "at most 3 training days per week" in llm.calls[0].prompt


async def test_feedback_is_in_prompt() -> None:
    llm = FakeLLMClient(scripts={"training": [VALID]})

    await run_training_worker(llm, make_profile(), TASK, feedback="Week 2 has no rest day.")

    assert "Reviewer feedback to fix:\nWeek 2 has no rest day." in llm.calls[0].prompt


async def test_no_feedback_block_without_feedback() -> None:
    llm = FakeLLMClient(scripts={"training": [VALID]})

    await run_training_worker(llm, make_profile(), TASK)

    assert "Reviewer feedback" not in llm.calls[0].prompt


async def test_invalid_json_is_repaired_once() -> None:
    llm = FakeLLMClient(scripts={"training": ["this is not json", VALID]})

    plan = await run_training_worker(llm, make_profile(), TASK)

    assert len(plan.weeks) == 4
    assert len(llm.calls) == 2
    assert "previous answer was invalid" in llm.calls[1].prompt


async def test_limitation_tags_are_listed_as_requirement() -> None:
    llm = FakeLLMClient(scripts={"training": [VALID]})

    await run_training_worker(llm, make_profile(limitations=["knee"]), TASK)

    assert "do not use exercises with these tags: knee_load_high" in llm.calls[0].prompt
