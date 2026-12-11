from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import run_pipeline
from coachcrew.llm.base import LLMRequest
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.rules.nutrition_rules import check_nutrition
from tests.factories import make_nutrition_plan, make_profile


def _calls(llm: FakeLLMClient, agent: str) -> list[LLMRequest]:
    return [request for request in llm.calls if request.agent == agent]


def _deps(llm: FakeLLMClient) -> GraphDeps:
    return GraphDeps(runtime=None, llm=llm, settings=Settings(_env_file=None))


async def test_only_the_flagged_worker_is_called_again() -> None:
    profile = make_profile()
    bad = make_nutrition_plan(daily_kcal_target=3000).model_dump_json()  # macros do not add up
    good = make_nutrition_plan().model_dump_json()
    llm = FakeLLMClient(default=demo_response, scripts={"nutrition": [bad, good]})

    result = await run_pipeline(profile, _deps(llm), run_id="rev01")

    assert len(_calls(llm, "nutrition")) == 2
    assert len(_calls(llm, "training")) == 1
    assert len(_calls(llm, "recovery")) == 1
    assert result.report.verdict is not None
    assert result.report.verdict.decision == "accepted"
    assert result.report.revision_rounds == 1
    assert result.report.success is True


async def test_revision_prompt_contains_the_rule_feedback() -> None:
    profile = make_profile()
    bad_plan = make_nutrition_plan(daily_kcal_target=3000)
    llm = FakeLLMClient(
        default=demo_response,
        scripts={
            "nutrition": [bad_plan.model_dump_json(), make_nutrition_plan().model_dump_json()]
        },
    )

    await run_pipeline(profile, _deps(llm), run_id="rev02")

    messages = [v.message for v in check_nutrition(bad_plan, profile) if v.severity == "error"]
    assert messages
    second_prompt = _calls(llm, "nutrition")[1].prompt
    for message in messages:
        assert message in second_prompt


async def test_invalid_nutrition_is_revised_twice_then_accepted_with_warnings() -> None:
    bad = make_nutrition_plan(daily_kcal_target=3000).model_dump_json()
    llm = FakeLLMClient(default=demo_response, scripts={"nutrition": [bad]})

    result = await run_pipeline(make_profile(), _deps(llm), run_id="rev03")

    assert len(_calls(llm, "nutrition")) == 3  # 1 attempt + 2 revisions
    assert len(_calls(llm, "training")) == 1
    assert len(_calls(llm, "recovery")) == 1
    assert result.report.verdict is not None
    assert result.report.verdict.decision == "accepted_with_warnings"
    assert result.report.revision_rounds == 2
    assert result.report.success is True
