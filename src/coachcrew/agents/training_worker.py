"""Training worker: writes the 4-week training plan."""

from coachcrew.agents.prompts import TRAINING_SYSTEM, feedback_block, join_blocks, profile_summary
from coachcrew.llm.base import LLMClient, LLMRequest
from coachcrew.llm.structured import complete_structured, schema_prompt
from coachcrew.models.plan import TrainingPlan
from coachcrew.models.planner import WorkerTask
from coachcrew.models.profile import ClientProfile
from coachcrew.rules.safety_rules import LIMITATION_EXCLUDED_TAGS


def _requirements(profile: ClientProfile) -> str:
    """Hard requirements. They mirror the training rules, so the model can meet them first time."""
    excluded: set[str] = set()
    for limitation in profile.limitations:
        excluded |= LIMITATION_EXCLUDED_TAGS.get(limitation, set())
    lines = [
        "Hard requirements:",
        "- exactly 4 weeks, each with exactly 7 days (day 1 to 7, each day once).",
        f"- at most {profile.available_days} training days per week; all other days are rest days.",
        "- at least one rest day per week.",
        "- every training day has at least one exercise.",
        f"- each session fits in {profile.session_minutes} minutes.",
        "- at most 40 sets per day.",
    ]
    if excluded:
        lines.append(f"- do not use exercises with these tags: {', '.join(sorted(excluded))}")
    return "\n".join(lines)


def _task_block(task: WorkerTask) -> str:
    lines = ["Your sub-task:", task.instructions]
    if task.constraints:
        lines.append("Constraints:")
        lines.extend(f"- {constraint}" for constraint in task.constraints)
    return "\n".join(lines)


async def run_training_worker(
    llm: LLMClient,
    profile: ClientProfile,
    task: WorkerTask,
    feedback: str | None = None,
    *,
    attempt: int = 1,
) -> TrainingPlan:
    """Ask the model for a training plan and return it validated against `TrainingPlan`."""
    prompt = join_blocks(
        "Client profile:\n" + profile_summary(profile),
        _task_block(task),
        _requirements(profile),
        feedback_block(feedback),
        schema_prompt(TrainingPlan),
    )
    request = LLMRequest(agent="training", system=TRAINING_SYSTEM, prompt=prompt, attempt=attempt)
    plan, _ = await complete_structured(llm, request, TrainingPlan)
    return plan
