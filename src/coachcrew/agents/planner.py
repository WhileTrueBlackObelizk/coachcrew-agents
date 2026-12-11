"""Planner agent: splits the job into one sub-task per worker and adds fixed constraints."""

from coachcrew.agents.prompts import PLANNER_SYSTEM, join_blocks, profile_summary
from coachcrew.llm.base import LLMClient, LLMRequest
from coachcrew.llm.structured import complete_structured, schema_prompt
from coachcrew.models.plan import SECTIONS
from coachcrew.models.planner import PlannerOutput, WorkerTask
from coachcrew.models.profile import ClientProfile
from coachcrew.rules.nutrition_rules import DIET_EXCLUDED_TAGS
from coachcrew.rules.safety_rules import LIMITATION_EXCLUDED_TAGS

PLANNER_TASK = (
    "Task: split the coaching job into three sub-tasks, one each for training, nutrition and "
    "recovery. Give concrete instructions and constraints per sub-task, and global constraints "
    "that apply to all of them."
)


def derived_constraints(profile: ClientProfile) -> list[str]:
    """Constraints computed from the profile. The planner must not drop them."""
    constraints = [f"max {profile.available_days} training days per week"]
    for limitation in profile.limitations:
        excluded = LIMITATION_EXCLUDED_TAGS.get(limitation)
        if excluded:
            constraints.append(f"avoid tags: {', '.join(sorted(excluded))}")
    for diet in profile.dietary_preferences:
        excluded = DIET_EXCLUDED_TAGS.get(diet)
        if excluded:
            constraints.append(f"avoid meal tags: {', '.join(sorted(excluded))}")
    return constraints


def _unique(values: list[str]) -> list[str]:
    """Drop duplicates and keep the first occurrence."""
    return list(dict.fromkeys(values))


async def run_planner(llm: LLMClient, profile: ClientProfile, *, attempt: int = 1) -> PlannerOutput:
    """Ask the model for worker tasks and return them with the derived constraints added."""
    prompt = join_blocks(
        "Client profile:\n" + profile_summary(profile),
        PLANNER_TASK,
        schema_prompt(PlannerOutput),
    )
    request = LLMRequest(
        agent="planner",
        system=PLANNER_SYSTEM,
        prompt=prompt,
        attempt=attempt,
        profile=profile.model_copy(update={"notes": ""}),
    )
    output, _ = await complete_structured(llm, request, PlannerOutput)

    tasks: dict[str, WorkerTask] = {}
    for section in SECTIONS:
        tasks[section] = output.tasks.get(section) or WorkerTask(
            instructions=f"Create the {section} part of the plan."
        )
    return PlannerOutput(
        tasks=tasks,
        global_constraints=_unique(output.global_constraints + derived_constraints(profile)),
    )
