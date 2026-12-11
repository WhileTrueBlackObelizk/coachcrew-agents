"""Tests for plan, worker-result and planner models."""

import pytest
from pydantic import ValidationError

from coachcrew.models import (
    SECTIONS,
    Exercise,
    FullPlan,
    Meal,
    MobilityRoutine,
    NutritionPlan,
    PlannerOutput,
    RecoveryPlan,
    TrainingDay,
    TrainingPlan,
    TrainingWeek,
    WorkerResult,
    WorkerTask,
)


def _training_plan() -> TrainingPlan:
    rest = TrainingDay(day=7, is_rest_day=True)
    work = TrainingDay(
        day=1,
        is_rest_day=False,
        focus="full body",
        exercises=[
            Exercise(name="squat", sets=3, reps="8-10", rest_seconds=90, tags=["knee_load_high"])
        ],
    )
    weeks = [TrainingWeek(week=w, days=[work, rest]) for w in range(1, 5)]
    return TrainingPlan(weeks=weeks, notes="simple block")


def _nutrition_plan() -> NutritionPlan:
    meal = Meal(name="oats", kcal=450, protein_g=20, carbs_g=60, fat_g=12, tags=["dairy"])
    return NutritionPlan(
        daily_kcal_target=2200, protein_g=140, carbs_g=240, fat_g=70, sample_meals=[meal]
    )


def _recovery_plan() -> RecoveryPlan:
    routine = MobilityRoutine(name="hip flexor stretch", minutes=10, focus_areas=["hips"])
    return RecoveryPlan(
        rest_days_per_week=2, sleep_hours_target=7.5, mobility_routines=[routine], deload_week=4
    )


def test_each_section_model_builds() -> None:
    assert len(_training_plan().weeks) == 4
    assert _nutrition_plan().sample_meals[0].name == "oats"
    assert _recovery_plan().deload_week == 4


@pytest.mark.parametrize(
    "model",
    [_training_plan(), _nutrition_plan(), _recovery_plan()],
    ids=["training", "nutrition", "recovery"],
)
def test_json_round_trip(model: TrainingPlan | NutritionPlan | RecoveryPlan) -> None:
    restored = type(model).model_validate_json(model.model_dump_json())
    assert restored == model


def test_full_plan_round_trip_with_sources() -> None:
    plan = FullPlan(
        client_id="demo-01",
        training=_training_plan(),
        nutrition=_nutrition_plan(),
        recovery=None,
        section_sources={"training": "llm", "nutrition": "template", "recovery": "unavailable"},
    )
    restored = FullPlan.model_validate_json(plan.model_dump_json())
    assert restored == plan


def test_full_plan_defaults_are_independent() -> None:
    first = FullPlan(client_id="a")
    second = FullPlan(client_id="b")
    first.warnings.append("x")
    first.section_sources["training"] = "llm"
    assert second.warnings == []
    assert second.section_sources == {}


def test_worker_result_requires_matching_section() -> None:
    with pytest.raises(ValidationError):
        WorkerResult(section="training", source="llm")
    with pytest.raises(ValidationError):
        WorkerResult(section="nutrition", source="template", training=_training_plan())


def test_worker_result_unavailable_allows_empty_section() -> None:
    result = WorkerResult(section="recovery", source="unavailable")
    assert result.recovery is None


def test_worker_result_accepts_matching_section() -> None:
    result = WorkerResult(section="recovery", source="fallback_model", recovery=_recovery_plan())
    assert result.recovery is not None


def test_sections_tuple() -> None:
    assert SECTIONS == ("training", "nutrition", "recovery")


def test_planner_output_round_trip() -> None:
    planner = PlannerOutput(
        tasks={s: WorkerTask(instructions=f"plan {s}", constraints=["be safe"]) for s in SECTIONS},
        global_constraints=["no medical claims"],
    )
    restored = PlannerOutput.model_validate_json(planner.model_dump_json())
    assert restored == planner


@pytest.mark.parametrize("sets", [0, 11])
def test_exercise_sets_bounds(sets: int) -> None:
    with pytest.raises(ValidationError):
        Exercise(name="curl", sets=sets, reps="10", rest_seconds=60)


@pytest.mark.parametrize("week", [0, 5])
def test_training_week_bounds(week: int) -> None:
    with pytest.raises(ValidationError):
        TrainingWeek(week=week, days=[])


def test_extra_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Meal.model_validate(
            {"name": "x", "kcal": 1, "protein_g": 0, "carbs_g": 0, "fat_g": 0, "color": "red"}
        )
