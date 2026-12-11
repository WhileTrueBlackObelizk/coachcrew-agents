from pathlib import Path
from typing import Any

import pytest

from coachcrew.fallbacks import nutrition_template, recovery_template, training_template
from coachcrew.models.plan import FullPlan
from coachcrew.models.profile import ClientProfile
from coachcrew.rules import check_plan
from tests.factories import make_profile

EXAMPLE_PATHS = sorted(Path("examples/profiles").glob("*.json"))


def _error_messages(profile: ClientProfile) -> list[str]:
    """Build the three templates for the profile and return every error-severity violation."""
    plan = FullPlan(
        client_id=profile.client_id,
        training=training_template(profile),
        nutrition=nutrition_template(profile),
        recovery=recovery_template(profile),
    )
    return [v.message for v in check_plan(plan, profile) if v.severity == "error"]


@pytest.mark.parametrize("path", EXAMPLE_PATHS, ids=lambda path: path.stem)
def test_templates_pass_rules_for_example_profiles(path: Path) -> None:
    profile = ClientProfile.model_validate_json(path.read_text(encoding="utf-8"))

    assert _error_messages(profile) == []


GRID_LIMITATIONS: list[list[str]] = [[], ["knee"], ["knee", "lower_back", "shoulder"]]
GRID_DIETS: list[list[str]] = [[], ["vegan"], ["vegetarian", "gluten_free"]]


@pytest.mark.parametrize("available_days", range(1, 8))
@pytest.mark.parametrize("limitations", GRID_LIMITATIONS, ids=lambda v: "+".join(v) or "none")
@pytest.mark.parametrize("diets", GRID_DIETS, ids=lambda v: "+".join(v) or "none")
def test_templates_pass_rules_for_profile_grid(
    available_days: int, limitations: list[str], diets: list[str]
) -> None:
    profile = make_profile(
        available_days=available_days,
        limitations=limitations,
        dietary_preferences=diets,
    )

    assert _error_messages(profile) == []


EXTREME_PROFILES: list[dict[str, Any]] = [
    {"age": 90, "sex": "female", "weight_kg": 30.0, "height_cm": 120.0, "goal": "fat_loss"},
    {"age": 16, "sex": "male", "weight_kg": 250.0, "height_cm": 230.0, "goal": "muscle_gain"},
    {"age": 35, "sex": None, "weight_kg": 80.0, "height_cm": 180.0, "goal": "general_fitness"},
]


@pytest.mark.parametrize("values", EXTREME_PROFILES, ids=["light", "heavy", "typical"])
def test_nutrition_template_keeps_macros_consistent_at_the_extremes(
    values: dict[str, Any],
) -> None:
    profile = make_profile(**values)

    assert _error_messages(profile) == []


def test_templates_are_deterministic() -> None:
    profile = make_profile(limitations=["knee"], dietary_preferences=["vegan"])

    assert training_template(profile) == training_template(profile)
    assert nutrition_template(profile) == nutrition_template(profile)
    assert recovery_template(profile) == recovery_template(profile)
