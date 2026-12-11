import pytest

from coachcrew.agents.judge import run_llm_judge
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.plan import FullPlan
from coachcrew.models.verdict import JudgeResult
from coachcrew.resilience.errors import SchemaValidationError
from tests.factories import make_nutrition_plan, make_recovery_plan, make_training_plan

VALID = JudgeResult(score=7.5, comments=["sections fit together"]).model_dump_json()


def _plan() -> FullPlan:
    return FullPlan(
        client_id="client-test",
        training=make_training_plan(),
        nutrition=make_nutrition_plan(),
        recovery=make_recovery_plan(),
        section_sources={"training": "llm", "nutrition": "llm", "recovery": "llm"},
    )


async def test_judge_returns_score_and_comments() -> None:
    llm = FakeLLMClient(scripts={"judge": [VALID]})

    result = await run_llm_judge(llm, _plan())

    assert result == JudgeResult(score=7.5, comments=["sections fit together"])
    assert llm.calls[0].agent == "judge"


async def test_prompt_contains_plan_and_criteria() -> None:
    llm = FakeLLMClient(scripts={"judge": [VALID]})

    await run_llm_judge(llm, _plan())

    prompt = llm.calls[0].prompt
    assert '"client_id":"client-test"' in prompt
    assert "progression" in prompt
    assert "coherence" in prompt


async def test_invalid_answer_is_repaired_once() -> None:
    llm = FakeLLMClient(scripts={"judge": ["no json here", VALID]})

    result = await run_llm_judge(llm, _plan())

    assert result.score == 7.5
    assert len(llm.calls) == 2


async def test_score_out_of_range_is_rejected_after_repair() -> None:
    out_of_range = '{"score": 11, "comments": []}'
    llm = FakeLLMClient(scripts={"judge": [out_of_range]})

    with pytest.raises(SchemaValidationError):
        await run_llm_judge(llm, _plan())
    assert len(llm.calls) == 2
