from coachcrew.agents.planner import derived_constraints, run_planner
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.planner import PlannerOutput, WorkerTask
from tests.factories import make_profile

PLANNER_JSON = PlannerOutput(
    tasks={
        "training": WorkerTask(instructions="Full body 3 days.", constraints=["3 days"]),
        "nutrition": WorkerTask(instructions="Around 2000 kcal."),
    },
    global_constraints=["be concise"],
).model_dump_json()


async def test_planner_request_and_output() -> None:
    llm = FakeLLMClient(scripts={"planner": [PLANNER_JSON]})
    profile = make_profile()

    output = await run_planner(llm, profile)

    assert len(llm.calls) == 1
    assert llm.calls[0].agent == "planner"
    assert output.tasks["training"].instructions == "Full body 3 days."


async def test_missing_section_gets_default_task() -> None:
    llm = FakeLLMClient(scripts={"planner": [PLANNER_JSON]})

    output = await run_planner(llm, make_profile())

    assert set(output.tasks) == {"training", "nutrition", "recovery"}
    assert output.tasks["recovery"].instructions == "Create the recovery part of the plan."


async def test_derived_constraints_added_without_duplicates() -> None:
    raw = PlannerOutput(
        tasks={},
        global_constraints=["be concise", "max 3 training days per week"],
    ).model_dump_json()
    llm = FakeLLMClient(scripts={"planner": [raw]})
    profile = make_profile(
        available_days=3,
        limitations=["knee"],
        dietary_preferences=["vegan"],
    )

    output = await run_planner(llm, profile)

    assert output.global_constraints.count("max 3 training days per week") == 1
    assert "be concise" in output.global_constraints
    assert "avoid tags: knee_load_high" in output.global_constraints
    assert "avoid meal tags: dairy, egg, fish, meat" in output.global_constraints


def test_derived_constraints_for_unknown_keys_are_empty() -> None:
    profile = make_profile(limitations=["elbow"], dietary_preferences=["keto"])

    assert derived_constraints(profile) == ["max 3 training days per week"]


async def test_notes_are_not_sent_to_the_llm() -> None:
    llm = FakeLLMClient(scripts={"planner": [PLANNER_JSON]})
    profile = make_profile(notes="SECRET-NOTE-XYZ")

    await run_planner(llm, profile)

    assert "SECRET-NOTE-XYZ" not in llm.calls[0].prompt
    assert "SECRET-NOTE-XYZ" not in llm.calls[0].system
