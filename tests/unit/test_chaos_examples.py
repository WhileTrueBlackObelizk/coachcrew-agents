"""Every chaos scenario in examples/chaos must load with the same validation as user configs."""

from pathlib import Path

import pytest

from coachcrew.llm.chaos import load_chaos_config

CHAOS_DIR = Path(__file__).resolve().parents[2] / "examples" / "chaos"
CHAOS_FILES = sorted(CHAOS_DIR.glob("*.yaml"))


def test_chaos_examples_exist() -> None:
    assert len(CHAOS_FILES) == 6


@pytest.mark.parametrize("path", CHAOS_FILES, ids=lambda p: p.name)
def test_chaos_example_loads(path: Path) -> None:
    config = load_chaos_config(path)
    assert config.enabled is True
    assert config.agents
