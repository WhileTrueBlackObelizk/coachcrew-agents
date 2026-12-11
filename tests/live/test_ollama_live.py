"""Live check against a real local Ollama server. Skipped by default (marker `live`).

Run with: uv run pytest -m live tests/live/test_ollama_live.py
"""

import json

import pytest

from coachcrew.config import get_settings
from coachcrew.llm.base import LLMRequest
from coachcrew.llm.ollama_client import OllamaClient


@pytest.mark.live
async def test_local_ollama_returns_json() -> None:
    settings = get_settings()
    client = OllamaClient(settings.ollama_base_url, settings.llm_model)
    request = LLMRequest(
        agent="planner",
        system="Answer with a JSON object only.",
        prompt='Return the JSON object {"ok": true}.',
    )
    response = await client.complete(request)
    assert isinstance(json.loads(response.text), dict)
