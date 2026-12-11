"""Recovery worker: rest days, sleep target and mobility routines."""

from coachcrew.agents.prompts import (
    RECOVERY_SYSTEM,
    feedback_block,
    join_blocks,
    profile_summary,
    task_block,
)
from coachcrew.llm.base import LLMClient, LLMRequest
from coachcrew.llm.structured import complete_structured, schema_prompt
from coachcrew.models.plan import RecoveryPlan
from coachcrew.models.planner import WorkerTask
from coachcrew.models.profile import ClientProfile

SLEEP_HOURS_MIN = 7.0
SLEEP_HOURS_MAX = 9.0


def rest_days_for(profile: ClientProfile) -> int:
    """Rest days per week: the days not used for training, and at least one."""
    return max(1, 7 - profile.available_days)


def _requirements(profile: ClientProfile) -> str:
    """Hard requirements for the recovery section."""
    lines = [
        "Hard requirements:",
        f"- rest_days_per_week must be {rest_days_for(profile)}.",
        f"- sleep_hours_target between {SLEEP_HOURS_MIN} and {SLEEP_HOURS_MAX} hours.",
        "- at least one mobility routine, each 1 to 90 minutes.",
    ]
    if profile.limitations:
        lines.append(
            "- include a mobility routine for each limitation: " + ", ".join(profile.limitations)
        )
    return "\n".join(lines)


async def run_recovery_worker(
    llm: LLMClient,
    profile: ClientProfile,
    task: WorkerTask,
    feedback: str | None = None,
    *,
    attempt: int = 1,
) -> RecoveryPlan:
    """Ask the model for a recovery plan and return it validated against `RecoveryPlan`."""
    prompt = join_blocks(
        "Client profile:\n" + profile_summary(profile),
        task_block(task),
        _requirements(profile),
        feedback_block(feedback),
        schema_prompt(RecoveryPlan),
    )
    request = LLMRequest(
        agent="recovery",
        system=RECOVERY_SYSTEM,
        prompt=prompt,
        attempt=attempt,
        profile=profile.model_copy(update={"notes": ""}),
    )
    plan, _ = await complete_structured(llm, request, RecoveryPlan)
    return plan
