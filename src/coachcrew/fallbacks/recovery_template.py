"""Rule-based recovery template built from profile fields.

Generic educational template, not medical advice. Rest days are the days the training template
leaves free, and there is one general mobility routine plus one routine per known limitation.
"""

from coachcrew.models.plan import MobilityRoutine, RecoveryPlan
from coachcrew.models.profile import ClientProfile

MAX_TRAINING_DAYS = 6  # same cap as the training template, so at least one rest day remains
SLEEP_HOURS_TARGET = 8.0
DELOAD_WEEK = 4  # same week as the deload in the training template

# Limitation key -> (routine name, focus areas). Unknown keys are ignored.
LIMITATION_ROUTINES: dict[str, tuple[str, list[str]]] = {
    "knee": ("Gentle knee mobility", ["knee"]),
    "lower_back": ("Cat-cow and hip flexor stretch", ["lower_back", "hips"]),
    "shoulder": ("Shoulder circles and band pass-throughs", ["shoulder"]),
}


def recovery_template(profile: ClientProfile) -> RecoveryPlan:
    """Build a recovery plan with `7 - training days` rest days per week."""
    training_days = min(profile.available_days, MAX_TRAINING_DAYS)
    routines = [
        MobilityRoutine(name="General mobility flow", minutes=10, focus_areas=["full_body"])
    ]
    for limitation in profile.limitations:
        if limitation in LIMITATION_ROUTINES:
            name, focus_areas = LIMITATION_ROUTINES[limitation]
            routines.append(MobilityRoutine(name=name, minutes=8, focus_areas=list(focus_areas)))
    return RecoveryPlan(
        rest_days_per_week=7 - training_days,
        sleep_hours_target=SLEEP_HOURS_TARGET,
        mobility_routines=routines,
        deload_week=DELOAD_WEEK,
        notes="Generic educational template, not medical advice.",
    )
