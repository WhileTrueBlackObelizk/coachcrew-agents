"""Built-in demo answers so that `LLM_PROVIDER=fake` works end to end without a model.

The answers are fixed and ignore the client profile. They only prove that the pipeline runs
and that the output matches the schemas. WP12 replaces the worker answers with the
profile-aware templates.
"""

from collections.abc import Callable

from pydantic import BaseModel

from coachcrew.llm.base import LLMRequest
from coachcrew.models.plan import (
    Exercise,
    Meal,
    MobilityRoutine,
    NutritionPlan,
    RecoveryPlan,
    TrainingDay,
    TrainingPlan,
    TrainingWeek,
)
from coachcrew.models.planner import PlannerOutput, WorkerTask
from coachcrew.models.verdict import JudgeResult
from coachcrew.resilience.errors import ConfigurationError

TRAINING_DAYS = (1, 3, 5)  # every other day, the rest are rest days


def _exercises() -> list[Exercise]:
    return [
        Exercise(name="Goblet squat", sets=3, reps="8-10", rest_seconds=90),
        Exercise(name="Push-up", sets=3, reps="8-12", rest_seconds=60),
        Exercise(name="Dumbbell row", sets=3, reps="10-12", rest_seconds=60),
    ]


def _training_plan() -> TrainingPlan:
    weeks = []
    for week in range(1, 5):
        days = []
        for day in range(1, 8):
            if day in TRAINING_DAYS:
                days.append(
                    TrainingDay(
                        day=day, is_rest_day=False, focus="Full body", exercises=_exercises()
                    )
                )
            else:
                days.append(TrainingDay(day=day, is_rest_day=True, focus="Rest"))
        weeks.append(TrainingWeek(week=week, days=days))
    return TrainingPlan(weeks=weeks)


def _nutrition_plan() -> NutritionPlan:
    # 4*120 + 4*220 + 9*70 = 1990 kcal, within 10 % of the 2000 kcal target.
    return NutritionPlan(
        daily_kcal_target=2000,
        protein_g=120,
        carbs_g=220,
        fat_g=70,
        sample_meals=[
            Meal(name="Oats with berries", kcal=600, protein_g=25, carbs_g=90, fat_g=15),
            Meal(name="Rice bowl with tofu", kcal=700, protein_g=50, carbs_g=80, fat_g=25),
            Meal(name="Potato and lentil stew", kcal=700, protein_g=45, carbs_g=50, fat_g=30),
        ],
    )


def _recovery_plan() -> RecoveryPlan:
    return RecoveryPlan(
        rest_days_per_week=2,
        sleep_hours_target=8.0,
        mobility_routines=[
            MobilityRoutine(name="Hip and hamstring stretch", minutes=10, focus_areas=["hips"]),
            MobilityRoutine(name="Thoracic rotation", minutes=8, focus_areas=["upper_back"]),
        ],
    )


def _planner_output() -> PlannerOutput:
    return PlannerOutput(
        tasks={
            "training": WorkerTask(
                instructions="Build a 4-week plan with three training days per week.",
                constraints=["Use plain exercises only."],
            ),
            "nutrition": WorkerTask(
                instructions="Give a daily calorie and macro target with sample meals.",
                constraints=["Keep macros consistent with the calorie target."],
            ),
            "recovery": WorkerTask(
                instructions="Give rest days, a sleep target and short mobility routines.",
                constraints=["Include at least one rest day per week."],
            ),
        },
        global_constraints=["No medical advice."],
    )


_ANSWERS: dict[str, Callable[[], BaseModel]] = {
    "planner": _planner_output,
    "training": _training_plan,
    "nutrition": _nutrition_plan,
    "recovery": _recovery_plan,
    "judge": lambda: JudgeResult(score=7.0, comments=["demo"]),
}


def demo_response(request: LLMRequest) -> str:
    """Return a valid JSON answer for the agent named in the request."""
    build = _ANSWERS.get(request.agent)
    if build is None:
        raise ConfigurationError(f"no demo answer for agent '{request.agent}'")
    return build().model_dump_json()
