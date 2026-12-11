"""Counters for one run, computed from its RunReport (no extra bookkeeping in the agents)."""

from pydantic import BaseModel, ConfigDict

from coachcrew.models.plan import SECTIONS
from coachcrew.models.run_report import AgentStatus, RunReport

DEGRADED_STATUSES = {AgentStatus.DEGRADED, AgentStatus.FAILED, AgentStatus.TIMED_OUT}


class RunMetrics(BaseModel):
    """Counters of one run.

    - llm_calls: all LLM attempts of all agents (the report's llm_calls).
    - retries: attempts beyond the first, summed per agent. Fallback-model attempts count too.
    - fallbacks: agents that ended on the fallback model.
    - degraded_sections: worker sections that ended as DEGRADED, FAILED or TIMED_OUT.
    - timeouts: failed levels whose last error was a timeout (retried timeouts that later worked
      are not in the report, so they are not counted).
    """

    model_config = ConfigDict(extra="forbid")

    llm_calls: int = 0
    retries: int = 0
    fallbacks: int = 0
    degraded_sections: int = 0
    timeouts: int = 0

    @classmethod
    def from_report(cls, report: RunReport) -> "RunMetrics":
        """Count the values above from the agent records of one report."""
        records = list(report.agents.values())
        return cls(
            llm_calls=report.llm_calls,
            retries=sum(max(record.attempts - 1, 0) for record in records),
            fallbacks=sum(1 for record in records if record.fallback_level == "fallback_model"),
            degraded_sections=sum(
                1
                for section in SECTIONS
                if section in report.agents and report.agents[section].status in DEGRADED_STATUSES
            ),
            timeouts=sum(
                1
                for record in records
                for error in record.errors
                if error.startswith("LLMTimeoutError:")
            ),
        )
