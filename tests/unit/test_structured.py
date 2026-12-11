import pytest
from pydantic import BaseModel

from coachcrew.llm.base import LLMRequest
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.llm.structured import complete_structured, extract_json, schema_prompt
from coachcrew.resilience.errors import (
    EmptyOutputError,
    InvalidOutputError,
    SchemaValidationError,
)


class Item(BaseModel):
    name: str
    count: int


GOOD = '{"name": "squat", "count": 3}'
WRONG_SHAPE = '{"name": "squat", "count": "three"}'


def _req(prompt: str = "make an item") -> LLMRequest:
    return LLMRequest(agent="training", system="sys", prompt=prompt)


async def test_valid_json_takes_one_call() -> None:
    client = FakeLLMClient(scripts={"training": [GOOD]})
    item, response = await complete_structured(client, _req(), Item)
    assert item == Item(name="squat", count=3)
    assert response.text == GOOD
    assert len(client.calls) == 1


async def test_fenced_json_is_accepted() -> None:
    client = FakeLLMClient(scripts={"training": [f"```json\n{GOOD}\n```"]})
    item, _ = await complete_structured(client, _req(), Item)
    assert item.name == "squat"
    assert len(client.calls) == 1


async def test_prose_around_json_is_accepted() -> None:
    client = FakeLLMClient(scripts={"training": [f"Here you go: {GOOD} Hope it helps."]})
    item, _ = await complete_structured(client, _req(), Item)
    assert item.count == 3
    assert len(client.calls) == 1


async def test_invalid_json_is_repaired_with_second_call() -> None:
    client = FakeLLMClient(scripts={"training": ["not json at all {", GOOD]})
    item, _ = await complete_structured(client, _req(), Item)
    assert item.name == "squat"
    assert len(client.calls) == 2


async def test_invalid_json_twice_raises_invalid_output_error_after_two_calls() -> None:
    client = FakeLLMClient(scripts={"training": ["{broken", "{still broken"]})
    with pytest.raises(InvalidOutputError) as info:
        await complete_structured(client, _req(), Item)
    assert type(info.value) is InvalidOutputError
    assert len(client.calls) == 2


async def test_schema_violation_is_repaired_with_second_call() -> None:
    client = FakeLLMClient(scripts={"training": [WRONG_SHAPE, GOOD]})
    item, _ = await complete_structured(client, _req(), Item)
    assert item.count == 3
    assert len(client.calls) == 2


async def test_schema_violation_twice_raises_schema_validation_error() -> None:
    client = FakeLLMClient(scripts={"training": [WRONG_SHAPE, WRONG_SHAPE]})
    with pytest.raises(SchemaValidationError):
        await complete_structured(client, _req(), Item)
    assert len(client.calls) == 2


async def test_empty_output_raises_without_repair() -> None:
    client = FakeLLMClient(scripts={"training": ["   "]})
    with pytest.raises(EmptyOutputError):
        await complete_structured(client, _req(), Item)
    assert len(client.calls) == 1


async def test_repair_prompt_contains_the_error_text() -> None:
    client = FakeLLMClient(scripts={"training": ["{broken}", GOOD]})
    await complete_structured(client, _req("ORIGINAL"), Item)
    repair = client.calls[1]
    assert repair.prompt.startswith("ORIGINAL")
    assert "Your previous answer was invalid" in repair.prompt
    assert "not valid JSON" in repair.prompt
    assert "Return ONLY valid JSON matching the schema." in repair.prompt


async def test_repair_keeps_agent_system_and_attempt() -> None:
    client = FakeLLMClient(scripts={"training": ["{broken", GOOD]})
    request = LLMRequest(agent="training", system="SYS", prompt="p", attempt=2, model="m1")
    await complete_structured(client, request, Item)
    repair = client.calls[1]
    assert (repair.agent, repair.system, repair.attempt, repair.model) == (
        "training",
        "SYS",
        2,
        "m1",
    )


async def test_schema_error_message_names_the_field_not_the_value() -> None:
    client = FakeLLMClient(scripts={"training": [WRONG_SHAPE, WRONG_SHAPE]})
    with pytest.raises(SchemaValidationError) as info:
        await complete_structured(client, _req(), Item)
    assert "count" in str(info.value)
    assert "three" not in str(info.value)


def test_extract_json_plain_object() -> None:
    assert extract_json(GOOD) == GOOD


def test_extract_json_strips_fences() -> None:
    assert extract_json(f"```\n{GOOD}\n```") == GOOD


def test_extract_json_empty_raises_empty_error() -> None:
    with pytest.raises(EmptyOutputError):
        extract_json("")


def test_extract_json_without_braces_raises_invalid_output() -> None:
    with pytest.raises(InvalidOutputError):
        extract_json("no object here")


def test_schema_prompt_contains_schema_fields() -> None:
    text = schema_prompt(Item)
    assert "ONLY" in text
    assert '"count"' in text
