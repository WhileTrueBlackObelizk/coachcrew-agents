"""Unit tests for the nutrition rules and check_plan (happy path, one case per rule_id)."""

from coachcrew.models.plan import FullPlan, Meal, RecoveryPlan
from coachcrew.rules import NutritionRanges, check_plan
from coachcrew.rules.nutrition_rules import check_nutrition
from tests.factories import (
    make_nutrition_plan,
    make_profile,
    make_training_plan,
)


def _rule_ids(plan_kwargs: dict[str, object], **profile_overrides: object) -> list[str]:
    """Run check_nutrition on a factory plan and return the rule ids in order."""
    plan = make_nutrition_plan(**plan_kwargs)
    violations = check_nutrition(plan, make_profile(**profile_overrides))
    return [violation.rule_id for violation in violations]


def test_valid_plan_has_no_violations() -> None:
    assert check_nutrition(make_nutrition_plan(), make_profile()) == []


def test_kcal_below_range() -> None:
    assert _rule_ids({"daily_kcal_target": 1100, "carbs_g": 100, "fat_g": 20}) == [
        "nutrition.kcal_range"
    ]


def test_kcal_above_range() -> None:
    assert _rule_ids({"daily_kcal_target": 4600, "fat_g": 360}) == ["nutrition.kcal_range"]


def test_kcal_range_is_configurable() -> None:
    plan = make_nutrition_plan()
    violations = check_nutrition(plan, make_profile(), NutritionRanges(max_kcal=1500))
    assert [violation.rule_id for violation in violations] == ["nutrition.kcal_range"]


def test_protein_range_uses_body_weight() -> None:
    # 80 kg client: 120 g is 1.5 g/kg (ok); 60 g is 0.75 g/kg (too low)
    assert check_nutrition(make_nutrition_plan(), make_profile(weight_kg=80.0)) == []
    low = check_nutrition(
        make_nutrition_plan(protein_g=60.0, carbs_g=260.0), make_profile(weight_kg=80.0)
    )
    assert [violation.rule_id for violation in low] == ["nutrition.protein_range"]


def test_protein_too_high_for_body_weight() -> None:
    violations = check_nutrition(make_nutrition_plan(), make_profile(weight_kg=40.0))
    assert [violation.rule_id for violation in violations] == ["nutrition.protein_range"]


def test_macro_consistency_error() -> None:
    # 4*120 + 4*220 + 9*200 = 2760 kcal against a 2000 kcal target
    assert _rule_ids({"fat_g": 200.0}) == ["nutrition.macro_consistency"]


def test_diet_conflict_names_meal_and_diet() -> None:
    meal = Meal(name="Chicken bowl", kcal=600, protein_g=40, carbs_g=60, fat_g=15, tags=["meat"])
    plan = make_nutrition_plan(sample_meals=[meal])
    violations = check_nutrition(plan, make_profile(dietary_preferences=["vegetarian"]))
    assert [violation.rule_id for violation in violations] == ["nutrition.diet_conflict"]
    assert "Chicken bowl" in violations[0].message
    assert "vegetarian" in violations[0].message


def test_no_meals_is_an_error() -> None:
    assert _rule_ids({"sample_meals": []}) == ["nutrition.no_meals"]


def test_all_violations_are_error_severity_in_nutrition_section() -> None:
    violations = check_nutrition(
        make_nutrition_plan(sample_meals=[], daily_kcal_target=900), make_profile()
    )
    assert violations
    assert all(v.section == "nutrition" and v.severity == "error" for v in violations)


def test_check_plan_skips_missing_sections() -> None:
    plan = FullPlan(client_id="client-test", training=make_training_plan(), nutrition=None)
    assert check_plan(plan, make_profile()) == []


def test_check_plan_recovery_without_rest_days_is_a_warning() -> None:
    recovery = RecoveryPlan(rest_days_per_week=0, sleep_hours_target=8.0, mobility_routines=[])
    plan = FullPlan(client_id="client-test", recovery=recovery)
    (violation,) = check_plan(plan, make_profile())
    assert violation.rule_id == "recovery.rest_days"
    assert violation.severity == "warning"
