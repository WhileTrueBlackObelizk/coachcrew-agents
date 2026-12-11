"""Prompt texts and prompt helpers shared by the planner and the workers.

Privacy: `profile_summary` never includes `ClientProfile.notes`. Free text is not sent to the LLM
in this demo (see docs/DECISIONS.md, D-009).
"""

from coachcrew.models.planner import WorkerTask
from coachcrew.models.profile import ClientProfile

PLANNER_SYSTEM = (
    "You are the planner of a fitness coaching team. You split the job into sub-tasks for "
    "the training, nutrition and recovery workers and list constraints. "
    "Educational demo, no medical advice. Answer with JSON only."
)
TRAINING_SYSTEM = (
    "You are the training worker. You write a 4-week training plan. "
    "Educational demo, no medical advice. Answer with JSON only."
)
NUTRITION_SYSTEM = (
    "You are the nutrition worker. You write a daily nutrition plan with sample meals. "
    "Educational demo, no medical advice. Answer with JSON only."
)
RECOVERY_SYSTEM = (
    "You are the recovery worker. You write rest days, sleep target and mobility routines. "
    "Educational demo, no medical advice. Answer with JSON only."
)


def _list_or_none(values: list[str]) -> str:
    return ", ".join(values) if values else "none"


def profile_summary(profile: ClientProfile) -> str:
    """Compact text of the client profile. All fields except `notes`."""
    sex = profile.sex or "not given"
    lines = [
        f"client_id: {profile.client_id}",
        f"age: {profile.age}",
        f"sex: {sex}",
        f"weight_kg: {profile.weight_kg}",
        f"height_cm: {profile.height_cm}",
        f"goal: {profile.goal}",
        f"fitness_level: {profile.fitness_level}",
        f"available_days: {profile.available_days} training days per week",
        f"session_minutes: {profile.session_minutes}",
        f"equipment: {_list_or_none(profile.equipment)}",
        f"limitations: {_list_or_none(profile.limitations)}",
        f"dietary_preferences: {_list_or_none(profile.dietary_preferences)}",
    ]
    return "\n".join(lines)


def feedback_block(feedback: str | None) -> str:
    """Reviewer feedback for a revision round, or an empty string."""
    if not feedback:
        return ""
    return f"Reviewer feedback to fix:\n{feedback}"


def join_blocks(*blocks: str) -> str:
    """Join prompt blocks with blank lines. Empty blocks are skipped."""
    return "\n\n".join(block for block in blocks if block)


def task_block(task: WorkerTask) -> str:
    lines = ["Your sub-task:", task.instructions]
    if task.constraints:
        lines.append("Constraints:")
        lines.extend(f"- {constraint}" for constraint in task.constraints)
    return "\n".join(lines)
