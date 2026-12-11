"""Safety rules: exercises tagged with a load type that conflicts with a known limitation."""

from coachcrew.models.plan import TrainingPlan
from coachcrew.models.profile import ClientProfile
from coachcrew.models.verdict import RuleViolation

# Known limitation keys and the exercise tags they exclude. Unknown keys are ignored.
LIMITATION_EXCLUDED_TAGS: dict[str, set[str]] = {
    "knee": {"knee_load_high"},
    "lower_back": {"spine_load_high"},
    "shoulder": {"overhead"},
}


def check_limitations(plan: TrainingPlan, profile: ClientProfile) -> list[RuleViolation]:
    """Return one error per exercise whose tags conflict with a limitation of the client."""
    violations: list[RuleViolation] = []
    for week in plan.weeks:
        for day in week.days:
            for exercise in day.exercises:
                conflicts = [
                    limitation
                    for limitation in profile.limitations
                    if set(exercise.tags) & LIMITATION_EXCLUDED_TAGS.get(limitation, set())
                ]
                if conflicts:
                    violations.append(
                        RuleViolation(
                            rule_id="safety.excluded_exercise",
                            section="training",
                            message=(
                                f"Week {week.week} day {day.day}: exercise '{exercise.name}' "
                                f"does not fit the limitation(s): {', '.join(conflicts)}."
                            ),
                        )
                    )
    return violations
