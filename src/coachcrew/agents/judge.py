"""LLM judge: scores the whole plan on soft criteria. Advisory only, see docs/DECISIONS.md D-010.

The judge score is stored in the verdict. It never changes the decision and never triggers a
revision. The rules in the evaluator decide.
"""

from coachcrew.agents.prompts import join_blocks
from coachcrew.llm.base import LLMClient, LLMRequest
from coachcrew.llm.structured import complete_structured, schema_prompt
from coachcrew.models.plan import FullPlan
from coachcrew.models.verdict import JudgeResult

JUDGE_SYSTEM = (
    "You are a reviewer of a fitness coaching plan. You score the plan on quality, not on "
    "rule compliance. Educational demo, no medical advice. Answer with JSON only."
)
JUDGE_CRITERIA = "\n".join(
    [
        "Criteria:",
        "- coherence: the training, nutrition and recovery sections fit together.",
        "- progression: the 4 training weeks build up sensibly.",
        "- clarity: a client can follow the plan without guessing.",
        "Score from 0 (poor) to 10 (excellent) and give short comments.",
    ]
)


async def run_llm_judge(llm: LLMClient, plan: FullPlan) -> JudgeResult:
    """Ask the model to score the plan and return the validated `JudgeResult`."""
    prompt = join_blocks(
        "Plan to review (JSON):\n" + plan.model_dump_json(),
        JUDGE_CRITERIA,
        schema_prompt(JudgeResult),
    )
    request = LLMRequest(agent="judge", system=JUDGE_SYSTEM, prompt=prompt)
    result, _ = await complete_structured(llm, request, JudgeResult)
    return result
