"""Edge cases for the deterministic rules: boundaries, combinations and check_plan routing."""

from coachcrew.models.plan import Exercise, FullPlan, Meal, RecoveryPlan, TrainingDay
from coachcrew.rules import check_plan
from coachcrew.rules.nutrition_rules import check_nutrition
from coachcrew.rules.safety_rules import check_limitations
from coachcrew.rules.training_rules import check_training
from tests.factories import make_nutrition_plan, make_profile, make_training_plan


def test_full_availability_without_rest_day_only_reports_no_rest_day() -> None:
    plan = make_training_plan(training_days_per_week=7)
    violations = check_training(plan, make_profile(available_days=7))
    assert [violation.rule_id for violation in violations] == ["training.no_rest_day"] * 4


def _day_with_sets(total_sets: list[int]) -> TrainingDay:
    """A training day with one exercise per entry in total_sets."""
    exercises = [
        Exercise(name=f"Set block {i}", sets=sets, reps="10", rest_seconds=60)
        for i, sets in enumerate(total_sets)
    ]
    return TrainingDay(day=1, is_rest_day=False, exercises=exercises)


def test_exactly_forty_sets_is_allowed() -> None:
    plan = make_training_plan()
    plan.weeks[0].days[0] = _day_with_sets([10, 10, 10, 10])
    assert check_training(plan, make_profile()) == []


def test_forty_one_sets_is_an_error() -> None:
    plan = make_training_plan()
    plan.weeks[0].days[0] = _day_with_sets([10, 10, 10, 10, 1])
    violations = check_training(plan, make_profile())
    assert [violation.rule_id for violation in violations] == ["training.volume"]


def test_macro_exactly_at_tolerance_boundary_is_allowed() -> None:
    # 4*120 + 4*250 + 9*80 = 2200, which is exactly +10 % of the 2000 kcal target
    plan = make_nutrition_plan(carbs_g=250.0, fat_g=80.0)
    assert check_nutrition(plan, make_profile()) == []


def test_macro_just_above_tolerance_is_an_error() -> None:
    # 4*120 + 4*252 + 9*80 = 2208, which is +10.4 % of the target
    plan = make_nutrition_plan(carbs_g=252.0, fat_g=80.0)
    violations = check_nutrition(plan, make_profile())
    assert [violation.rule_id for violation in violations] == ["nutrition.macro_consistency"]


def test_vegan_client_with_egg_meal_conflicts() -> None:
    meal = Meal(name="Omelette", kcal=500, protein_g=30, carbs_g=10, fat_g=35, tags=["egg"])
    plan = make_nutrition_plan(sample_meals=[meal])
    violations = check_nutrition(plan, make_profile(dietary_preferences=["vegan"]))
    assert [violation.rule_id for violation in violations] == ["nutrition.diet_conflict"]


def test_multiple_limitations_each_flag_their_own_exercise() -> None:
    plan = make_training_plan(training_days_per_week=1)
    plan.weeks[0].days[0].exercises = [
        Exercise(name="Leg extension", sets=3, reps="12", rest_seconds=60, tags=["knee_load_high"]),
        Exercise(name="Press", sets=3, reps="8", rest_seconds=90, tags=["overhead"]),
        Exercise(name="Row", sets=3, reps="8", rest_seconds=90, tags=["spine_load_high"]),
    ]
    violations = check_limitations(plan, make_profile(limitations=["knee", "shoulder"]))
    assert len(violations) == 2
    assert "Leg extension" in violations[0].message
    assert "Press" in violations[1].message


def test_check_plan_without_nutrition_checks_only_other_sections() -> None:
    training = make_training_plan()
    training.weeks = training.weeks[:3]
    plan = FullPlan(client_id="client-test", training=training, nutrition=None)
    violations = check_plan(plan, make_profile())
    assert [violation.rule_id for violation in violations] == ["training.week_count"]


def test_check_plan_without_training_checks_nutrition_only() -> None:
    plan = FullPlan(client_id="client-test", nutrition=make_nutrition_plan(sample_meals=[]))
    violations = check_plan(plan, make_profile())
    assert [violation.rule_id for violation in violations] == ["nutrition.no_meals"]


def test_recovery_warning_has_warning_severity_and_is_not_an_error() -> None:
    recovery = RecoveryPlan(rest_days_per_week=0, sleep_hours_target=8.0, mobility_routines=[])
    (violation,) = check_plan(FullPlan(client_id="client-test", recovery=recovery), make_profile())
    assert violation.rule_id == "recovery.rest_days"
    assert violation.severity == "warning"
    assert violation.section == "recovery"


def test_one_rest_day_satisfies_recovery_rule() -> None:
    recovery = RecoveryPlan(rest_days_per_week=1, sleep_hours_target=8.0, mobility_routines=[])
    assert check_plan(FullPlan(client_id="client-test", recovery=recovery), make_profile()) == []
