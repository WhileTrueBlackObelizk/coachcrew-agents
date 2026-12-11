"""The run report file: name, content and no profile notes."""

import json
from datetime import UTC, datetime
from pathlib import Path

from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import PipelineResult, run_pipeline
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.models.run_report import RunReport
from coachcrew.observability.report_writer import write_run_report
from tests.factories import make_profile

SECRET_NOTE = "SECRET-NOTE-123"


def _result(run_id: str) -> PipelineResult:
    report = RunReport(run_id=run_id, started_at=datetime.now(UTC), success=False, error="boom")
    return PipelineResult(plan=None, report=report)


def test_report_file_is_named_by_timestamp_and_run_id(tmp_path: Path) -> None:
    path = write_run_report(_result("abc123"), tmp_path / "runs")
    assert path.parent == tmp_path / "runs"
    assert path.name.endswith("_abc123.json")
    assert path.name[:8].isdigit() and "T" in path.name


def test_report_file_contains_run_id_and_is_valid_json(tmp_path: Path) -> None:
    path = write_run_report(_result("abc123"), tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["report"]["run_id"] == "abc123"
    assert data["report"]["error"] == "boom"
    assert data["plan"] is None


def test_unsafe_run_id_is_sanitized_in_file_name(tmp_path: Path) -> None:
    path = write_run_report(_result("../evil id"), tmp_path)
    assert path.parent == tmp_path
    assert "/" not in path.name and " " not in path.name


async def test_report_file_never_contains_profile_notes(tmp_path: Path) -> None:
    deps = GraphDeps(
        runtime=None,
        llm=FakeLLMClient(default=demo_response),
        settings=Settings(_env_file=None),
    )
    result = await run_pipeline(make_profile(notes=SECRET_NOTE), deps, run_id="notes-check")
    assert result.report.success is True

    path = write_run_report(result, tmp_path / "runs")
    assert SECRET_NOTE not in path.read_text(encoding="utf-8")
