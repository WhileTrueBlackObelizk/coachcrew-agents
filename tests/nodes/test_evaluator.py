from coachcrew.agents.evaluator import evaluate
from coachcrew.models.plan import (
    FullPlan,
    NutritionPlan,
    SectionSource,
    TrainingPlan,
)
from coachcrew.models.verdict import JudgeResult
from tests.factories import (
    make_nutrition_plan,
    make_profile,
    make_recovery_plan,
    make_training_plan,
)


def _plan(
    training: TrainingPlan | None = None,
    nutrition: NutritionPlan | None = None,
    sources: dict[str, SectionSource] | None = None,
) -> FullPlan:
    """All three sections from the LLM, valid for the default profile (3 training days)."""
    return FullPlan(
        client_id="client-test",
        training=training or make_training_plan(training_days_per_week=3),
        nutrition=nutrition or make_nutrition_plan(),
        recovery=make_recovery_plan(),
        section_sources=sources or {"training": "llm", "nutrition": "llm", "recovery": "llm"},
    )


def test_clean_plan_is_accepted() -> None:
    verdict = evaluate(_plan(), make_profile(), round=0, max_rounds=2)

    assert verdict.decision == "accepted"
    assert verdict.feedback == {}
    assert verdict.violations == []


def test_training_error_at_round_zero_asks_for_revision_of_training_only() -> None:
    plan = _plan(training=make_training_plan(training_days_per_week=4))

    verdict = evaluate(plan, make_profile(available_days=3), round=0, max_rounds=2)

    assert verdict.decision == "revise"
    assert set(verdict.feedback) == {"training"}
    assert verdict.feedback["training"].startswith("- ")


def test_training_error_at_max_rounds_is_accepted_with_warnings() -> None:
    plan = _plan(training=make_training_plan(training_days_per_week=4))

    verdict = evaluate(plan, make_profile(available_days=3), round=2, max_rounds=2)

    assert verdict.decision == "accepted_with_warnings"
    assert set(verdict.feedback) == {"training"}


def test_error_in_template_section_is_not_sent_back() -> None:
    plan = _plan(
        nutrition=make_nutrition_plan(daily_kcal_target=5000),
        sources={"training": "llm", "nutrition": "template", "recovery": "llm"},
    )

    verdict = evaluate(plan, make_profile(), round=0, max_rounds=2)

    assert "nutrition" not in verdict.feedback
    assert verdict.decision == "accepted_with_warnings"
    assert any(v.section == "nutrition" and v.severity == "error" for v in verdict.violations)


def test_judge_is_stored_without_changing_decision() -> None:
    judge = JudgeResult(score=8.5, comments=["consistent"])

    verdict = evaluate(_plan(), make_profile(), round=0, max_rounds=2, judge=judge)

    assert verdict.judge == judge
    assert verdict.decision == "accepted"
