"""Small factories for valid test objects. Every factory returns a valid model unless overridden."""

from typing import Any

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
from coachcrew.models.profile import ClientProfile


def make_profile(**overrides: Any) -> ClientProfile:
    """A valid beginner profile with 3 training days; override any field by keyword."""
    values: dict[str, Any] = {
        "client_id": "client-test",
        "age": 35,
        "sex": None,
        "weight_kg": 80.0,
        "height_cm": 180.0,
        "goal": "general_fitness",
        "fitness_level": "beginner",
        "available_days": 3,
        "session_minutes": 60,
        "equipment": ["dumbbells"],
        "limitations": [],
        "dietary_preferences": [],
        "notes": "",
    }
    values.update(overrides)
    return ClientProfile(**values)


def make_training_plan(
    training_days_per_week: int = 3, tags: list[str] | None = None
) -> TrainingPlan:
    """4 weeks x 7 days. First N days train (3 exercises x 3 sets), the rest are rest days."""
    exercise_tags = tags or []
    weeks: list[TrainingWeek] = []
    for week_number in range(1, 5):
        days: list[TrainingDay] = []
        for day_number in range(1, 8):
            if day_number <= training_days_per_week:
                exercises = [
                    Exercise(
                        name=f"Exercise {index}",
                        sets=3,
                        reps="8-10",
                        rest_seconds=90,
                        tags=list(exercise_tags),
                    )
                    for index in range(1, 4)
                ]
                days.append(
                    TrainingDay(
                        day=day_number, is_rest_day=False, focus="full body", exercises=exercises
                    )
                )
            else:
                days.append(TrainingDay(day=day_number, is_rest_day=True))
        weeks.append(TrainingWeek(week=week_number, days=days))
    return TrainingPlan(weeks=weeks)


def make_nutrition_plan(**overrides: Any) -> NutritionPlan:
    """2000 kcal: 120 g protein, 220 g carbs, 70 g fat (4*120 + 4*220 + 9*70 = 1990)."""
    meal = Meal(
        name="Oatmeal with yogurt",
        description="Oats, skyr, berries",
        kcal=600,
        protein_g=30.0,
        carbs_g=80.0,
        fat_g=15.0,
        tags=["dairy", "gluten"],
    )
    values: dict[str, Any] = {
        "daily_kcal_target": 2000,
        "protein_g": 120.0,
        "carbs_g": 220.0,
        "fat_g": 70.0,
        "sample_meals": [meal],
        "notes": "",
    }
    values.update(overrides)
    return NutritionPlan(**values)


def make_recovery_plan() -> RecoveryPlan:
    """Two rest days, 8 h sleep target and one mobility routine."""
    return RecoveryPlan(
        rest_days_per_week=2,
        sleep_hours_target=8.0,
        mobility_routines=[MobilityRoutine(name="Hip mobility", minutes=10, focus_areas=["hips"])],
    )
