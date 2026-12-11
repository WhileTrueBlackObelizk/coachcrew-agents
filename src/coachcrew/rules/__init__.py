"""Deterministic rules: pure functions that return rule violations for a plan."""

from coachcrew.models.plan import FullPlan, RecoveryPlan
from coachcrew.models.profile import ClientProfile
from coachcrew.models.verdict import RuleViolation
from coachcrew.rules.nutrition_rules import DIET_EXCLUDED_TAGS, NutritionRanges, check_nutrition
from coachcrew.rules.safety_rules import LIMITATION_EXCLUDED_TAGS, check_limitations
from coachcrew.rules.training_rules import check_training

__all__ = [
    "DIET_EXCLUDED_TAGS",
    "LIMITATION_EXCLUDED_TAGS",
    "NutritionRanges",
    "check_limitations",
    "check_nutrition",
    "check_plan",
    "check_training",
]


def check_plan(
    plan: FullPlan, profile: ClientProfile, ranges: NutritionRanges | None = None
) -> list[RuleViolation]:
    """Run all rules on the sections that are present (not None). Missing sections are skipped."""
    violations: list[RuleViolation] = []
    if plan.training is not None:
        violations.extend(check_training(plan.training, profile))
        violations.extend(check_limitations(plan.training, profile))
    if plan.nutrition is not None:
        violations.extend(check_nutrition(plan.nutrition, profile, ranges))
    if plan.recovery is not None:
        violations.extend(_check_recovery(plan.recovery))
    return violations


def _check_recovery(recovery: RecoveryPlan) -> list[RuleViolation]:
    """Warn (not error) when the recovery plan schedules no rest day at all."""
    if recovery.rest_days_per_week < 1:
        return [
            RuleViolation(
                rule_id="recovery.rest_days",
                section="recovery",
                message="Recovery plan schedules no rest days per week.",
                severity="warning",
            )
        ]
    return []
