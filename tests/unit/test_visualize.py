from pathlib import Path

from coachcrew.graph.visualize import export_mermaid


def test_export_mermaid_writes_file_with_graph_nodes(tmp_path: Path) -> None:
    target = tmp_path / "graph.mmd"

    text = export_mermaid(target)

    assert target.read_text(encoding="utf-8").strip() == text.strip()
    assert "planner" in text
    assert "evaluator" in text
