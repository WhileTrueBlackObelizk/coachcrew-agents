"""Nutrition worker: writes the daily nutrition plan with sample meals."""

from coachcrew.agents.prompts import (
    NUTRITION_SYSTEM,
    feedback_block,
    join_blocks,
    profile_summary,
    task_block,
)
from coachcrew.llm.base import LLMClient, LLMRequest
from coachcrew.llm.structured import complete_structured, schema_prompt
from coachcrew.models.plan import NutritionPlan
from coachcrew.models.planner import WorkerTask
from coachcrew.models.profile import ClientProfile
from coachcrew.rules.nutrition_rules import DIET_EXCLUDED_TAGS, NutritionRanges


def _requirements(profile: ClientProfile, ranges: NutritionRanges) -> str:
    """Hard requirements. They mirror the nutrition rules, so the model can meet them first time."""
    weight = profile.weight_kg
    excluded: set[str] = set()
    for diet in profile.dietary_preferences:
        excluded |= DIET_EXCLUDED_TAGS.get(diet, set())
    lines = [
        "Hard requirements:",
        f"- daily_kcal_target between {ranges.min_kcal} and {ranges.max_kcal} kcal.",
        f"- protein_g between {ranges.min_protein_g_per_kg * weight:.0f} and "
        f"{ranges.max_protein_g_per_kg * weight:.0f} g "
        f"({ranges.min_protein_g_per_kg} to {ranges.max_protein_g_per_kg} g per kg, "
        f"body weight {weight} kg).",
        "- 4 * protein_g + 4 * carbs_g + 9 * fat_g must be within "
        f"{ranges.macro_tolerance * 100:.0f} % of daily_kcal_target.",
        "- at least one sample meal.",
    ]
    if excluded:
        lines.append(f"- do not use meals with these tags: {', '.join(sorted(excluded))}")
    return "\n".join(lines)


async def run_nutrition_worker(
    llm: LLMClient,
    profile: ClientProfile,
    task: WorkerTask,
    feedback: str | None = None,
    *,
    attempt: int = 1,
) -> NutritionPlan:
    """Ask the model for a nutrition plan and return it validated against `NutritionPlan`."""
    prompt = join_blocks(
        "Client profile:\n" + profile_summary(profile),
        task_block(task),
        _requirements(profile, NutritionRanges()),
        feedback_block(feedback),
        schema_prompt(NutritionPlan),
    )
    request = LLMRequest(
        agent="nutrition",
        system=NUTRITION_SYSTEM,
        prompt=prompt,
        attempt=attempt,
        profile=profile.model_copy(update={"notes": ""}),
    )
    plan, _ = await complete_structured(llm, request, NutritionPlan)
    return plan
