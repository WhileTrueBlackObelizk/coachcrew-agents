"""Evaluator verdict: rule violations, optional judge score and feedback for revision."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from coachcrew.models.plan import Section

Decision = Literal["accepted", "revise", "accepted_with_warnings"]


class RuleViolation(BaseModel):
    """One failed deterministic rule, with the section it concerns."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    section: Section
    message: str
    severity: Literal["error", "warning"] = "error"


class JudgeResult(BaseModel):
    """Score from the optional LLM judge (0 = poor, 10 = excellent)."""

    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0, le=10)
    comments: list[str] = []


class EvaluatorVerdict(BaseModel):
    """Result of one evaluator round: decision, violations and per-section feedback."""

    model_config = ConfigDict(extra="forbid")

    decision: Decision
    round: int = 0
    violations: list[RuleViolation] = []
    feedback: dict[str, str] = {}  # section -> feedback, only for sections with error violations
    judge: JudgeResult | None = None
