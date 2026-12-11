"""The planner is required: if it fails completely, the run says so and calls no worker."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from coachcrew.cli import app
from coachcrew.graph.run import run_pipeline
from coachcrew.models.run_report import AgentStatus
from coachcrew.resilience.errors import LLMConnectionError, LLMTimeoutError
from tests.factories import make_profile
from tests.failure.conftest import DepsFactory

WORKER_AGENTS = {"training", "nutrition", "recovery"}
PROFILE = Path("examples/profiles/beginner.json")
PLANNER_DOWN_CHAOS = Path("examples/chaos/planner_down.yaml")


@pytest.mark.parametrize(
    ("fault", "expected_status"),
    [
        (LLMConnectionError("down"), AgentStatus.FAILED),
        (LLMTimeoutError("too slow"), AgentStatus.TIMED_OUT),
    ],
    ids=["connection_error", "timeout"],
)
async def test_planner_down_fails_the_run_explicitly(
    make_deps: DepsFactory, fault: Exception, expected_status: AgentStatus
) -> None:
    deps = make_deps(
        {"planner": [fault]},
        fallback_scripts={"planner": [fault]},
    )

    result = await run_pipeline(make_profile(), deps, run_id="planner-down")

    assert result.plan is None
    assert result.report.success is False
    assert result.report.error is not None
    assert result.report.error.startswith("planner failed")
    assert result.report.agents["planner"].status == expected_status
    called = {request.agent for request in deps.llm.calls}  # type: ignore[attr-defined]
    assert called == {"planner"}
    assert not called & WORKER_AGENTS


def test_cli_planner_down_exits_1_with_clear_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs_dir = tmp_path / "runs"
    monkeypatch.setenv("RUNS_DIR", str(runs_dir))
    result = CliRunner().invoke(
        app,
        [
            "plan",
            str(PROFILE),
            "--provider",
            "fake",
            "--chaos",
            str(PLANNER_DOWN_CHAOS),
        ],
    )

    assert result.exit_code == 1, result.output
    assert "Run failed" in result.output
    assert "planner failed" in result.output
    assert list(runs_dir.glob("*.json")), "the failed run report should go to RUNS_DIR"
