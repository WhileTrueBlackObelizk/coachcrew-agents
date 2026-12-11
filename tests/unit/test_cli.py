import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from coachcrew.cli import app

runner = CliRunner()
PROFILE = Path("examples/profiles/beginner.json")


@pytest.fixture(autouse=True)
def _runs_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CLI runs save a report file; keep those files out of the repo's runs/ directory."""
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))


def test_plan_json_with_fake_provider_succeeds() -> None:
    result = runner.invoke(app, ["plan", str(PROFILE), "--provider", "fake", "--json"])

    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["report"]["success"] is True
    assert data["plan"]["client_id"]


def test_plan_table_output_succeeds() -> None:
    result = runner.invoke(app, ["plan", str(PROFILE), "--provider", "fake"])

    assert result.exit_code == 0, result.output
    assert "Agents" in result.output
    assert "Verdict" in result.output


def test_plan_invalid_profile_exits_with_2(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('{"client_id": "x", "age": 5}', encoding="utf-8")

    result = runner.invoke(app, ["plan", str(bad), "--provider", "fake"])

    assert result.exit_code == 2
    assert "Invalid profile" in result.output


def test_plan_missing_file_exits_with_2(tmp_path: Path) -> None:
    result = runner.invoke(app, ["plan", str(tmp_path / "missing.json")])

    assert result.exit_code == 2


def test_plan_unknown_provider_exits_with_2() -> None:
    result = runner.invoke(app, ["plan", str(PROFILE), "--provider", "nope"])

    assert result.exit_code == 2


def test_graph_writes_mermaid_file(tmp_path: Path) -> None:
    target = tmp_path / "graph.mmd"

    result = runner.invoke(app, ["graph", "--out", str(target)])

    assert result.exit_code == 0, result.output
    text = target.read_text(encoding="utf-8")
    assert "planner" in text
    assert "evaluator" in text


CHAOS_YAML = """
enabled: true
seed: 42
hang_seconds: 0.2
agents:
  nutrition:
    fault: timeout
"""


def test_plan_chaos_nutrition_timeout_uses_fallback_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chaos_file = tmp_path / "chaos.yaml"
    chaos_file.write_text(CHAOS_YAML, encoding="utf-8")
    monkeypatch.setenv("AGENT_TIMEOUT_SECONDS", "0.05")
    monkeypatch.setenv("MAX_RETRIES", "0")

    result = runner.invoke(app, ["plan", str(PROFILE), "--chaos", str(chaos_file), "--json"])

    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["report"]["agents"]["nutrition"]["status"] == "fallback_used"


def test_plan_chaos_prints_summary_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chaos_file = tmp_path / "chaos.yaml"
    chaos_file.write_text(CHAOS_YAML, encoding="utf-8")
    monkeypatch.setenv("AGENT_TIMEOUT_SECONDS", "0.05")
    monkeypatch.setenv("MAX_RETRIES", "0")

    result = runner.invoke(app, ["plan", str(PROFILE), "--chaos", str(chaos_file)])

    assert result.exit_code == 0, result.output
    assert "Chaos mode: 1 agent(s) affected (seed=42)" in result.output


def test_plan_chaos_missing_file_exits_with_2(tmp_path: Path) -> None:
    result = runner.invoke(app, ["plan", str(PROFILE), "--chaos", str(tmp_path / "missing.yaml")])

    assert result.exit_code == 2


def test_plan_saves_run_report_by_default(tmp_path: Path) -> None:
    result = runner.invoke(app, ["plan", str(PROFILE), "--provider", "fake"])

    assert result.exit_code == 0, result.output
    saved = list((tmp_path / "runs").glob("*.json"))
    assert len(saved) == 1
    assert "Run report saved" in result.output


def test_plan_no_save_writes_nothing(tmp_path: Path) -> None:
    result = runner.invoke(app, ["plan", str(PROFILE), "--provider", "fake", "--no-save"])

    assert result.exit_code == 0, result.output
    assert not (tmp_path / "runs").exists()
