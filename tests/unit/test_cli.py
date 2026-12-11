import json
from pathlib import Path

from typer.testing import CliRunner

from coachcrew.cli import app

runner = CliRunner()
PROFILE = Path("examples/profiles/beginner.json")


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
