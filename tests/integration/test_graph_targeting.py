"""Feedback goes only to the section that broke a rule; the other workers are not called again."""

from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import run_pipeline
from coachcrew.llm.base import LLMRequest
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.rules.training_rules import check_training
from tests.factories import make_profile, make_training_plan


def _calls(llm: FakeLLMClient, agent: str) -> list[LLMRequest]:
    return [request for request in llm.calls if request.agent == agent]


async def test_too_many_training_days_revises_only_training() -> None:
    profile = make_profile()  # available_days = 3
    too_many_days = make_training_plan(training_days_per_week=7).model_dump_json()
    fitting = make_training_plan(training_days_per_week=3).model_dump_json()
    llm = FakeLLMClient(default=demo_response, scripts={"training": [too_many_days, fitting]})
    deps = GraphDeps(runtime=None, llm=llm, settings=Settings(_env_file=None))

    result = await run_pipeline(profile, deps, run_id="target01")

    assert len(_calls(llm, "training")) == 2
    assert len(_calls(llm, "nutrition")) == 1
    assert len(_calls(llm, "recovery")) == 1
    assert result.report.revision_rounds == 1
    assert result.report.verdict is not None
    assert result.report.verdict.decision == "accepted"
    assert result.report.success is True


async def test_revision_prompt_contains_only_the_training_feedback() -> None:
    profile = make_profile()
    too_many = make_training_plan(training_days_per_week=7)
    fitting = make_training_plan(training_days_per_week=3).model_dump_json()
    llm = FakeLLMClient(
        default=demo_response, scripts={"training": [too_many.model_dump_json(), fitting]}
    )
    deps = GraphDeps(runtime=None, llm=llm, settings=Settings(_env_file=None))

    await run_pipeline(profile, deps, run_id="target02")

    messages = [v.message for v in check_training(too_many, profile) if v.severity == "error"]
    assert messages
    second_prompt = _calls(llm, "training")[1].prompt
    for message in messages:
        assert message in second_prompt
    assert len(_calls(llm, "nutrition")) == 1
