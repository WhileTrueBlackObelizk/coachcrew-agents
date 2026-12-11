"""Rule-based nutrition template built from profile fields.

Generic educational template, not nutrition advice. The energy estimate is Mifflin-St Jeor
(basal metabolic rate) times an activity factor of 1.4, plus a goal adjustment. Protein is
1.6 g per kg body weight, fat is 25 % of the energy, and carbohydrates fill the rest, so the
macros always add up to the target.
"""

from coachcrew.models.plan import Meal, NutritionPlan
from coachcrew.models.profile import ClientProfile
from coachcrew.rules.nutrition_rules import DIET_EXCLUDED_TAGS, NutritionRanges

ACTIVITY_FACTOR = 1.4
GOAL_ADJUSTMENT_KCAL: dict[str, int] = {
    "fat_loss": -400,
    "muscle_gain": 250,
    "endurance": 0,
    "general_fitness": 0,
}
SEX_CONSTANT: dict[str, int] = {"male": 5, "female": -161}
OTHER_SEX_CONSTANT = -78  # midpoint of the male and female constants, used when sex is not given
PROTEIN_G_PER_KG = 1.6
FAT_SHARE_OF_KCAL = 0.25
KCAL_STEP = 50
MAX_SAMPLE_MEALS = 3

# Sample meals in a fixed order. Diet filters keep the ones that match the profile.
MEAL_LIBRARY: tuple[Meal, ...] = (
    Meal(
        name="Oats with milk and berries",
        kcal=550,
        protein_g=25,
        carbs_g=85,
        fat_g=14,
        tags=["dairy", "gluten"],
    ),
    Meal(
        name="Lentil and rice bowl",
        kcal=600,
        protein_g=25,
        carbs_g=95,
        fat_g=12,
        tags=[],
    ),
    Meal(
        name="Chicken and rice",
        kcal=650,
        protein_g=45,
        carbs_g=75,
        fat_g=15,
        tags=["meat"],
    ),
    Meal(
        name="Quinoa salad with chickpeas",
        kcal=550,
        protein_g=20,
        carbs_g=80,
        fat_g=14,
        tags=[],
    ),
    Meal(
        name="Tofu stir-fry with rice",
        kcal=600,
        protein_g=35,
        carbs_g=75,
        fat_g=18,
        tags=["gluten"],
    ),
)


def estimate_kcal(profile: ClientProfile) -> int:
    """Daily energy target in kcal, rounded to 50 kcal and clamped to the default ranges."""
    ranges = NutritionRanges()
    sex_constant = SEX_CONSTANT.get(profile.sex or "", OTHER_SEX_CONSTANT)
    bmr = 10 * profile.weight_kg + 6.25 * profile.height_cm - 5 * profile.age + sex_constant
    target = bmr * ACTIVITY_FACTOR + GOAL_ADJUSTMENT_KCAL[profile.goal]
    rounded = round(target / KCAL_STEP) * KCAL_STEP
    return min(max(rounded, ranges.min_kcal), ranges.max_kcal)


def _allowed_meals(profile: ClientProfile) -> list[Meal]:
    """Meals that contain none of the tags excluded by the client's diets."""
    excluded: set[str] = set()
    for diet in profile.dietary_preferences:
        excluded |= DIET_EXCLUDED_TAGS.get(diet, set())
    return [meal.model_copy() for meal in MEAL_LIBRARY if not excluded & set(meal.tags)]


def nutrition_template(profile: ClientProfile) -> NutritionPlan:
    """Build a nutrition plan whose macros add up to the daily target."""
    ranges = NutritionRanges()
    kcal = estimate_kcal(profile)
    weight = profile.weight_kg
    protein_g = round(
        min(
            max(PROTEIN_G_PER_KG * weight, ranges.min_protein_g_per_kg * weight),
            ranges.max_protein_g_per_kg * weight,
        ),
        1,
    )
    fat_g = round(kcal * FAT_SHARE_OF_KCAL / 9, 1)
    carbs_g = round(max(0.0, (kcal - 4 * protein_g - 9 * fat_g) / 4), 1)
    return NutritionPlan(
        daily_kcal_target=kcal,
        protein_g=protein_g,
        carbs_g=carbs_g,
        fat_g=fat_g,
        sample_meals=_allowed_meals(profile)[:MAX_SAMPLE_MEALS],
        notes="Generic educational template, not nutrition advice.",
    )
