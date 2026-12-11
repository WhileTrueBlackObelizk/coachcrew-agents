from coachcrew.agents.nutrition_worker import run_nutrition_worker
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.planner import WorkerTask
from tests.factories import make_nutrition_plan, make_profile

VALID = make_nutrition_plan().model_dump_json()
TASK = WorkerTask(instructions="Around 2000 kcal, high protein.")


async def test_valid_output_is_parsed() -> None:
    llm = FakeLLMClient(scripts={"nutrition": [VALID]})

    plan = await run_nutrition_worker(llm, make_profile(), TASK)

    assert plan.daily_kcal_target == 2000
    assert llm.calls[0].agent == "nutrition"
    assert "Around 2000 kcal, high protein." in llm.calls[0].prompt


async def test_prompt_contains_ranges_and_macro_rule() -> None:
    llm = FakeLLMClient(scripts={"nutrition": [VALID]})
    profile = make_profile(weight_kg=80.0)

    await run_nutrition_worker(llm, profile, TASK)

    prompt = llm.calls[0].prompt
    assert "between 1200 and 4500 kcal" in prompt
    assert "between 64 and 200 g" in prompt  # 0.8 and 2.5 g per kg at 80 kg
    assert "within 10 % of daily_kcal_target" in prompt


async def test_diet_tags_are_listed_as_requirement() -> None:
    llm = FakeLLMClient(scripts={"nutrition": [VALID]})

    await run_nutrition_worker(llm, make_profile(dietary_preferences=["vegetarian"]), TASK)

    assert "do not use meals with these tags: fish, meat" in llm.calls[0].prompt


async def test_feedback_is_in_prompt() -> None:
    llm = FakeLLMClient(scripts={"nutrition": [VALID]})

    await run_nutrition_worker(llm, make_profile(), TASK, feedback="Protein too low.")

    assert "Reviewer feedback to fix:\nProtein too low." in llm.calls[0].prompt


async def test_invalid_json_is_repaired_once() -> None:
    llm = FakeLLMClient(scripts={"nutrition": ["{broken", VALID]})

    plan = await run_nutrition_worker(llm, make_profile(), TASK)

    assert plan.daily_kcal_target == 2000
    assert len(llm.calls) == 2
