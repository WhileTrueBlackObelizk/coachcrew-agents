"""Deterministic training rules: week layout, availability, rest days, empty sessions and volume."""

from coachcrew.models.plan import TrainingDay, TrainingPlan, TrainingWeek
from coachcrew.models.profile import ClientProfile
from coachcrew.models.verdict import RuleViolation

WEEK_COUNT = 4
DAYS_PER_WEEK = 7
MAX_SETS_PER_DAY = 40


def check_training(plan: TrainingPlan, profile: ClientProfile) -> list[RuleViolation]:
    """Return all training rule violations. An empty list means the plan passes."""
    violations: list[RuleViolation] = []
    if len(plan.weeks) != WEEK_COUNT:
        violations.append(
            _error(
                "training.week_count",
                f"Training plan has {len(plan.weeks)} weeks, expected {WEEK_COUNT}.",
            )
        )
    for week in plan.weeks:
        violations.extend(_check_week(week, profile))
    return violations


def _check_week(week: TrainingWeek, profile: ClientProfile) -> list[RuleViolation]:
    """Check one week: day layout, availability and rest days, then each day."""
    violations: list[RuleViolation] = []
    day_numbers = sorted(day.day for day in week.days)
    if day_numbers != list(range(1, DAYS_PER_WEEK + 1)):
        violations.append(
            _error(
                "training.days_per_week",
                f"Week {week.week} must have exactly 7 days numbered 1 to 7, found {day_numbers}.",
            )
        )

    training_days = [day for day in week.days if not day.is_rest_day]
    if len(training_days) > profile.available_days:
        violations.append(
            _error(
                "training.too_many_days",
                f"Week {week.week} has {len(training_days)} training days, "
                f"but the client is available {profile.available_days} days per week.",
            )
        )

    if not any(day.is_rest_day for day in week.days):
        violations.append(_error("training.no_rest_day", f"Week {week.week} has no rest day."))

    for day in week.days:
        violations.extend(_check_day(week.week, day))
    return violations


def _check_day(week_number: int, day: TrainingDay) -> list[RuleViolation]:
    """Check one day: training days need exercises; total sets must stay within the volume bound."""
    violations: list[RuleViolation] = []
    if not day.is_rest_day and not day.exercises:
        violations.append(
            _error(
                "training.empty_session",
                f"Week {week_number} day {day.day} is a training day without exercises.",
            )
        )

    total_sets = sum(exercise.sets for exercise in day.exercises)
    if total_sets > MAX_SETS_PER_DAY:
        violations.append(
            _error(
                "training.volume",
                f"Week {week_number} day {day.day} has {total_sets} sets, "
                f"the limit is {MAX_SETS_PER_DAY}.",
            )
        )
    return violations


def _error(rule_id: str, message: str) -> RuleViolation:
    """Build an error-severity violation for the training section."""
    return RuleViolation(rule_id=rule_id, section="training", message=message)
