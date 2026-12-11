"""Every example profile runs through the whole graph with the fake provider."""

from pathlib import Path

import pytest

from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import run_pipeline
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.profile import ClientProfile

PROFILE_DIR = Path("examples/profiles")
PROFILE_PATHS = sorted(PROFILE_DIR.glob("*.json"))


@pytest.mark.parametrize("profile_path", PROFILE_PATHS, ids=lambda path: path.stem)
async def test_example_profile_produces_an_accepted_plan(profile_path: Path) -> None:
    profile = ClientProfile.model_validate_json(profile_path.read_text(encoding="utf-8"))
    llm = FakeLLMClient(default=demo_response)
    deps = GraphDeps(runtime=None, llm=llm, settings=Settings(_env_file=None))

    result = await run_pipeline(profile, deps, run_id=f"e2e-{profile_path.stem}"[:12])

    assert result.report.success is True
    assert result.plan is not None
    assert result.plan.training is not None
    assert result.plan.nutrition is not None
    assert result.plan.recovery is not None
    assert result.report.verdict is not None
    assert result.report.verdict.decision in {"accepted", "accepted_with_warnings"}


@pytest.mark.parametrize("profile_path", PROFILE_PATHS, ids=lambda path: path.stem)
async def test_example_report_is_json_serializable(profile_path: Path) -> None:
    profile = ClientProfile.model_validate_json(profile_path.read_text(encoding="utf-8"))
    llm = FakeLLMClient(default=demo_response)
    deps = GraphDeps(runtime=None, llm=llm, settings=Settings(_env_file=None))

    result = await run_pipeline(profile, deps, run_id=f"json-{profile_path.stem}"[:12])

    dumped = result.model_dump_json()
    assert '"success":true' in dumped.replace(" ", "")
