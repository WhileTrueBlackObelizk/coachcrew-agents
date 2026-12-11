"""Unit tests for the training rules: the happy path and one case per rule_id."""

from coachcrew.models.plan import Exercise, TrainingDay, TrainingPlan
from coachcrew.rules.training_rules import check_training
from tests.factories import make_profile, make_training_plan


def _rule_ids(plan: TrainingPlan, **profile_overrides: int) -> list[str]:
    """Run check_training and return only the rule ids, in order."""
    violations = check_training(plan, make_profile(**profile_overrides))
    return [violation.rule_id for violation in violations]


def test_valid_plan_has_no_violations() -> None:
    assert check_training(make_training_plan(training_days_per_week=3), make_profile()) == []


def test_week_count_must_be_four() -> None:
    plan = make_training_plan()
    plan.weeks = plan.weeks[:3]
    assert _rule_ids(plan) == ["training.week_count"]


def test_days_per_week_must_be_seven_unique_days() -> None:
    plan = make_training_plan()
    plan.weeks[0].days = plan.weeks[0].days[:6]
    assert _rule_ids(plan) == ["training.days_per_week"]


def test_days_per_week_rejects_duplicate_day_numbers() -> None:
    plan = make_training_plan()
    plan.weeks[1].days[6].day = 1
    assert _rule_ids(plan) == ["training.days_per_week"]


def test_too_many_training_days_for_availability() -> None:
    plan = make_training_plan(training_days_per_week=4)
    assert _rule_ids(plan, available_days=3) == ["training.too_many_days"] * 4


def test_no_rest_day_in_a_week() -> None:
    plan = make_training_plan(training_days_per_week=7)
    assert _rule_ids(plan, available_days=7) == ["training.no_rest_day"] * 4


def test_empty_training_day_is_an_error() -> None:
    plan = make_training_plan()
    plan.weeks[2].days[0].exercises = []
    assert _rule_ids(plan) == ["training.empty_session"]


def test_rest_day_without_exercises_is_fine() -> None:
    plan = make_training_plan()
    rest_day = plan.weeks[0].days[6]
    assert rest_day.is_rest_day and rest_day.exercises == []
    assert check_training(plan, make_profile()) == []


def test_volume_above_forty_sets_is_an_error() -> None:
    plan = make_training_plan()
    heavy_day = TrainingDay(
        day=1,
        is_rest_day=False,
        exercises=[Exercise(name="Heavy", sets=9, reps="5", rest_seconds=120) for _ in range(5)],
    )
    plan.weeks[0].days[0] = heavy_day
    violations = check_training(plan, make_profile())
    assert [v.rule_id for v in violations] == ["training.volume"]
    assert violations[0].section == "training"
    assert violations[0].severity == "error"
