"""Built-in demo answers so that `LLM_PROVIDER=fake` works end to end without a model.

The worker answers come from the rule-based templates in `coachcrew.fallbacks`, built for one
fixed demo profile. The request has no profile object, so the answers ignore the real client
profile. They only prove that the pipeline runs offline and that the output matches the schemas.
"""

from collections.abc import Callable

from pydantic import BaseModel

from coachcrew.fallbacks import nutrition_template, recovery_template, training_template
from coachcrew.llm.base import LLMRequest
from coachcrew.models.plan import NutritionPlan, RecoveryPlan, TrainingPlan
from coachcrew.models.planner import PlannerOutput, WorkerTask
from coachcrew.models.profile import ClientProfile
from coachcrew.models.verdict import JudgeResult
from coachcrew.resilience.errors import ConfigurationError

# A fictional beginner with 3 training days and no limitations or diet.
DEMO_PROFILE = ClientProfile(
    client_id="demo-client",
    age=35,
    sex=None,
    weight_kg=80.0,
    height_cm=180.0,
    goal="general_fitness",
    fitness_level="beginner",
    available_days=3,
    session_minutes=60,
    equipment=["dumbbells"],
    limitations=[],
    dietary_preferences=[],
    notes="",
)


def _training_plan() -> TrainingPlan:
    return training_template(DEMO_PROFILE)


def _nutrition_plan() -> NutritionPlan:
    return nutrition_template(DEMO_PROFILE)


def _recovery_plan() -> RecoveryPlan:
    return recovery_template(DEMO_PROFILE)


def _planner_output() -> PlannerOutput:
    return PlannerOutput(
        tasks={
            "training": WorkerTask(
                instructions="Build a 4-week plan with three training days per week.",
                constraints=["Use plain exercises only."],
            ),
            "nutrition": WorkerTask(
                instructions="Give a daily calorie and macro target with sample meals.",
                constraints=["Keep macros consistent with the calorie target."],
            ),
            "recovery": WorkerTask(
                instructions="Give rest days, a sleep target and short mobility routines.",
                constraints=["Include at least one rest day per week."],
            ),
        },
        global_constraints=["No medical advice."],
    )


_ANSWERS: dict[str, Callable[[], BaseModel]] = {
    "planner": _planner_output,
    "training": _training_plan,
    "nutrition": _nutrition_plan,
    "recovery": _recovery_plan,
    "judge": lambda: JudgeResult(score=7.0, comments=["demo"]),
}


def demo_response(request: LLMRequest) -> str:
    """Return a valid JSON answer for the agent named in the request."""
    build = _ANSWERS.get(request.agent)
    if build is None:
        raise ConfigurationError(f"no demo answer for agent '{request.agent}'")
    return build().model_dump_json()
