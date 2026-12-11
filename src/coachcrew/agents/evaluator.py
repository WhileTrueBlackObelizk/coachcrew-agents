"""Evaluator: decides whether a plan is accepted or sent back for revision. No LLM call."""

from coachcrew.models.plan import FullPlan
from coachcrew.models.profile import ClientProfile
from coachcrew.models.verdict import Decision, EvaluatorVerdict, JudgeResult, RuleViolation
from coachcrew.rules import check_plan
from coachcrew.rules.nutrition_rules import NutritionRanges

# Only model answers can be revised. Templates and missing sections are never sent back.
REVISABLE_SOURCES = frozenset({"llm", "fallback_model"})


def _feedback(plan: FullPlan, violations: list[RuleViolation]) -> dict[str, str]:
    """Bullet list of error messages per revisable section."""
    messages: dict[str, list[str]] = {}
    for violation in violations:
        if violation.severity != "error":
            continue
        if plan.section_sources.get(violation.section) not in REVISABLE_SOURCES:
            continue
        messages.setdefault(violation.section, []).append(violation.message)
    return {
        section: "\n".join(f"- {text}" for text in texts) for section, texts in messages.items()
    }


def _decision(
    violations: list[RuleViolation], feedback: dict[str, str], round: int, max_rounds: int
) -> Decision:
    """accepted without errors; revise while rounds are left; otherwise accept with warnings."""
    if not any(violation.severity == "error" for violation in violations):
        return "accepted"
    if feedback and round < max_rounds:
        return "revise"
    return "accepted_with_warnings"


def evaluate(
    plan: FullPlan,
    profile: ClientProfile,
    round: int,
    max_rounds: int,
    ranges: NutritionRanges | None = None,
    judge: JudgeResult | None = None,
) -> EvaluatorVerdict:
    """Run the rules and return the verdict. The judge score is stored but does not decide."""
    violations = check_plan(plan, profile, ranges)
    feedback = _feedback(plan, violations)
    return EvaluatorVerdict(
        decision=_decision(violations, feedback, round, max_rounds),
        round=round,
        violations=violations,
        feedback=feedback,
        judge=judge,
    )
