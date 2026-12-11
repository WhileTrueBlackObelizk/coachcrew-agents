from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import run_pipeline
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.run_report import AgentStatus
from tests.factories import make_profile


async def test_happy_path_produces_all_three_sections() -> None:
    llm = FakeLLMClient(default=demo_response)
    deps = GraphDeps(runtime=None, llm=llm, settings=Settings(_env_file=None))

    result = await run_pipeline(make_profile(), deps, run_id="happy01")

    assert result.plan is not None
    assert result.plan.training is not None
    assert result.plan.nutrition is not None
    assert result.plan.recovery is not None
    assert result.report.success is True
    assert result.report.degraded is False
    assert result.report.error is None
    assert len(llm.calls) == 4
    assert result.report.llm_calls == 4
    for agent in ("planner", "training", "nutrition", "recovery"):
        assert result.report.agents[agent].status == AgentStatus.OK
