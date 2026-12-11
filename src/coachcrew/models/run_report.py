"""Run report: per-agent status, timing and errors for one pipeline run."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from coachcrew.models.verdict import EvaluatorVerdict

FallbackLevel = Literal["none", "fallback_model", "template"]


class AgentStatus(StrEnum):
    """Outcome of one agent inside a run."""

    OK = "ok"
    RETRIED_OK = "retried_ok"
    FALLBACK_USED = "fallback_used"
    DEGRADED = "degraded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"


class AgentRecord(BaseModel):
    """What happened to one agent: attempts, duration, sanitized errors and fallback level."""

    model_config = ConfigDict(extra="forbid")

    agent: str
    status: AgentStatus
    attempts: int = 0  # total LLM attempts incl. fallback model attempts
    duration_ms: float = 0.0
    errors: list[str] = []  # sanitized "<ErrorClass>: <short message>", no profile text
    fallback_level: FallbackLevel = "none"


class RunReport(BaseModel):
    """Summary of one pipeline run, written next to the plan."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    started_at: datetime
    finished_at: datetime | None = None
    success: bool = False
    degraded: bool = False
    error: str | None = None
    agents: dict[str, AgentRecord] = {}  # key = agent name
    revision_rounds: int = 0
    verdict: EvaluatorVerdict | None = None
    llm_calls: int = 0
    approved: bool | None = None  # None when the run had no human approval step
