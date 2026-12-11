"""API tests with FastAPI's TestClient: fake provider, tiny timeouts, no repo files written."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coachcrew.api import app, get_settings_dep
from coachcrew.config import Settings
from coachcrew.llm.chaos import AgentChaos, ChaosConfig


def _profile_json(**overrides: Any) -> dict[str, Any]:
    """A valid client profile as JSON-compatible dict."""
    profile: dict[str, Any] = {
        "client_id": "api-test-1",
        "age": 35,
        "weight_kg": 80.0,
        "height_cm": 180.0,
        "goal": "muscle_gain",
        "fitness_level": "intermediate",
        "available_days": 4,
        "session_minutes": 60,
        "equipment": ["dumbbells"],
        "limitations": [],
        "dietary_preferences": [],
        "notes": "Private note that must not appear in the response report.",
    }
    profile.update(overrides)
    return profile


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    """TestClient with settings overridden: fake provider, 0.05 s timeout, no retries."""
    settings = Settings(
        _env_file=None,
        llm_provider="fake",
        agent_timeout_seconds=0.05,
        max_retries=0,
        runs_dir=str(tmp_path / "runs"),
    )
    app.dependency_overrides[get_settings_dep] = lambda: settings
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_plan_happy_path_returns_all_three_sections(client: TestClient) -> None:
    response = client.post("/plan", json={"profile": _profile_json()})

    assert response.status_code == 200
    body = response.json()
    assert body["report"]["success"] is True
    assert body["report"]["degraded"] is False
    assert body["plan"]["training"] is not None
    assert body["plan"]["nutrition"] is not None
    assert body["plan"]["recovery"] is not None
    assert "Private note" not in response.text


def test_failing_nutrition_worker_returns_200_degraded_with_template(client: TestClient) -> None:
    chaos = ChaosConfig(
        apply_to_fallback=True,
        agents={"nutrition": AgentChaos(fault="exception", probability=1.0)},
    )

    response = client.post("/plan", json={"profile": _profile_json(), "chaos": chaos.model_dump()})

    assert response.status_code == 200
    body = response.json()
    assert body["report"]["success"] is True
    assert body["report"]["degraded"] is True
    assert body["plan"]["section_sources"]["nutrition"] == "template"


def test_planner_down_returns_200_with_success_false_and_error(client: TestClient) -> None:
    chaos = ChaosConfig(
        apply_to_fallback=True,
        agents={"planner": AgentChaos(fault="exception", probability=1.0)},
    )

    response = client.post("/plan", json={"profile": _profile_json(), "chaos": chaos.model_dump()})

    assert response.status_code == 200
    body = response.json()
    assert body["report"]["success"] is False
    assert body["report"]["error"]


def test_invalid_profile_returns_422(client: TestClient) -> None:
    response = client.post("/plan", json={"profile": _profile_json(age=5)})

    assert response.status_code == 422
