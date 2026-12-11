"""Nutrition rules: configurable kcal and protein ranges, macro consistency and diet conflicts.

The rules check plan arithmetic and ranges only. They make no medical claims.
"""

from pydantic import BaseModel, ConfigDict

from coachcrew.models.plan import NutritionPlan
from coachcrew.models.profile import ClientProfile
from coachcrew.models.verdict import RuleViolation

# Known diet keys and the meal tags they exclude.
DIET_EXCLUDED_TAGS: dict[str, set[str]] = {
    "vegetarian": {"meat", "fish"},
    "vegan": {"meat", "fish", "dairy", "egg"},
    "lactose_free": {"dairy"},
    "gluten_free": {"gluten"},
}


class NutritionRanges(BaseModel):
    """Configurable bounds for the nutrition rules. Defaults are generic sanity limits."""

    model_config = ConfigDict(extra="forbid")

    min_kcal: int = 1200
    max_kcal: int = 4500
    min_protein_g_per_kg: float = 0.8
    max_protein_g_per_kg: float = 2.5
    macro_tolerance: float = 0.10  # allowed relative difference between macro kcal and target


def check_nutrition(
    plan: NutritionPlan, profile: ClientProfile, ranges: NutritionRanges | None = None
) -> list[RuleViolation]:
    """Return all nutrition rule violations. An empty list means the plan passes."""
    bounds = ranges or NutritionRanges()
    violations: list[RuleViolation] = []

    if not plan.sample_meals:
        violations.append(_error("nutrition.no_meals", "Nutrition plan has no sample meals."))

    if not bounds.min_kcal <= plan.daily_kcal_target <= bounds.max_kcal:
        violations.append(
            _error(
                "nutrition.kcal_range",
                f"Daily target {plan.daily_kcal_target} kcal is outside "
                f"{bounds.min_kcal} to {bounds.max_kcal} kcal.",
            )
        )

    protein_per_kg = plan.protein_g / profile.weight_kg
    if not bounds.min_protein_g_per_kg <= protein_per_kg <= bounds.max_protein_g_per_kg:
        violations.append(
            _error(
                "nutrition.protein_range",
                f"Protein {plan.protein_g:.0f} g is {protein_per_kg:.2f} g/kg body weight, "
                f"outside {bounds.min_protein_g_per_kg} to {bounds.max_protein_g_per_kg} g/kg.",
            )
        )

    macro_kcal = 4 * plan.protein_g + 4 * plan.carbs_g + 9 * plan.fat_g
    target = plan.daily_kcal_target
    if target > 0 and abs(macro_kcal - target) / target > bounds.macro_tolerance:
        violations.append(
            _error(
                "nutrition.macro_consistency",
                f"Macros add up to {macro_kcal:.0f} kcal, target is {target} kcal "
                f"(tolerance {bounds.macro_tolerance:.0%}).",
            )
        )

    for diet in profile.dietary_preferences:
        excluded = DIET_EXCLUDED_TAGS.get(diet, set())
        for meal in plan.sample_meals:
            conflicts = set(meal.tags) & excluded
            if conflicts:
                violations.append(
                    _error(
                        "nutrition.diet_conflict",
                        f"Meal '{meal.name}' conflicts with diet '{diet}' "
                        f"(tags: {', '.join(sorted(conflicts))}).",
                    )
                )
    return violations


def _error(rule_id: str, message: str) -> RuleViolation:
    """Build an error-severity violation for the nutrition section."""
    return RuleViolation(rule_id=rule_id, section="nutrition", message=message)
