"""Unit tests for the limitation exclusion rules."""

from coachcrew.models.plan import Exercise
from coachcrew.rules.safety_rules import LIMITATION_EXCLUDED_TAGS, check_limitations
from tests.factories import make_profile, make_training_plan


def test_no_limitations_means_no_violations() -> None:
    plan = make_training_plan(tags=["knee_load_high", "spine_load_high", "overhead"])
    assert check_limitations(plan, make_profile(limitations=[])) == []


def test_knee_limitation_excludes_knee_load_high() -> None:
    plan = make_training_plan(tags=["knee_load_high"])
    violations = check_limitations(plan, make_profile(limitations=["knee"]))
    assert len(violations) == 4 * 3 * 3  # every exercise of every training day in 4 weeks
    assert all(v.rule_id == "safety.excluded_exercise" for v in violations)
    assert all(v.section == "training" for v in violations)


def test_lower_back_limitation_excludes_spine_load_high() -> None:
    plan = make_training_plan(training_days_per_week=1, tags=["spine_load_high"])
    violations = check_limitations(plan, make_profile(limitations=["lower_back"]))
    assert len(violations) == 4 * 3


def test_shoulder_limitation_excludes_overhead() -> None:
    plan = make_training_plan(training_days_per_week=1, tags=["overhead"])
    violations = check_limitations(plan, make_profile(limitations=["shoulder"]))
    assert len(violations) == 4 * 3


def test_unrelated_tag_is_allowed() -> None:
    plan = make_training_plan(tags=["overhead"])
    assert check_limitations(plan, make_profile(limitations=["knee"])) == []


def test_message_names_week_day_exercise_and_limitation() -> None:
    plan = make_training_plan(training_days_per_week=1)
    plan.weeks[1].days[0].exercises[0] = Exercise(
        name="Back squat", sets=3, reps="5", rest_seconds=120, tags=["knee_load_high"]
    )
    (violation,) = check_limitations(plan, make_profile(limitations=["knee"]))
    assert "Week 2" in violation.message
    assert "day 1" in violation.message
    assert "Back squat" in violation.message
    assert "knee" in violation.message


def test_unknown_limitation_key_is_ignored() -> None:
    plan = make_training_plan(tags=["knee_load_high", "spine_load_high", "overhead"])
    assert check_limitations(plan, make_profile(limitations=["ankle"])) == []


def test_multiple_limitations_one_violation_per_exercise() -> None:
    plan = make_training_plan(training_days_per_week=1)
    plan.weeks[0].days[0].exercises = [
        Exercise(
            name="Overhead lunge",
            sets=3,
            reps="6",
            rest_seconds=90,
            tags=["knee_load_high", "overhead"],
        )
    ]
    violations = check_limitations(plan, make_profile(limitations=["knee", "shoulder"]))
    assert len(violations) == 1
    assert "knee" in violations[0].message and "shoulder" in violations[0].message


def test_rest_days_are_not_checked() -> None:
    plan = make_training_plan(training_days_per_week=0)
    assert all(day.is_rest_day for week in plan.weeks for day in week.days)
    assert (
        check_limitations(plan, make_profile(limitations=["knee", "lower_back", "shoulder"])) == []
    )


def test_mapping_covers_three_known_limitations() -> None:
    assert set(LIMITATION_EXCLUDED_TAGS) == {"knee", "lower_back", "shoulder"}
