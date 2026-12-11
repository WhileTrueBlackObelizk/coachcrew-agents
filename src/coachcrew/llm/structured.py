"""Structured output: turn a model's text into a validated Pydantic object.

Strategy: one call, parse and validate. If the answer is not JSON or does not match the
schema, send exactly one repair request that shows the error. Empty answers are not repaired.
"""

import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from coachcrew.llm.base import LLMClient, LLMRequest, LLMResponse
from coachcrew.resilience.errors import (
    EmptyOutputError,
    InvalidOutputError,
    SchemaValidationError,
)

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)
_MAX_BAD_OUTPUT_CHARS = 2000


def extract_json(text: str) -> str:
    """Return the JSON object inside a model answer.

    Removes ```json fences and any prose around the object (first "{" to last "}").
    """
    if not text.strip():
        raise EmptyOutputError("model returned an empty answer")
    match = _FENCE.search(text)
    candidate = match.group(1) if match else text
    if not candidate.strip():
        raise EmptyOutputError("model returned an empty code block")
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end < start:
        raise InvalidOutputError("no JSON object found in answer")
    return candidate[start : end + 1]


def schema_prompt(schema: type[BaseModel]) -> str:
    """Instruction text that tells the model which JSON shape to return."""
    shape = json.dumps(schema.model_json_schema())
    return (
        "Return ONLY one JSON object that matches this JSON Schema. "
        f"No prose, no code fences.\nSchema: {shape}"
    )


def _parse(text: str, schema: type[T]) -> T:  # noqa: UP047
    """Extract, decode and validate one answer. Raises the taxonomy errors."""
    raw = extract_json(text)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidOutputError(f"answer is not valid JSON ({exc.msg})") from exc
    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        raise SchemaValidationError(_short_validation_summary(exc)) from exc


def _short_validation_summary(exc: ValidationError) -> str:
    """Field paths and messages only. Input values are left out (they may contain client data)."""
    parts = []
    for item in exc.errors()[:3]:
        location = ".".join(str(part) for part in item["loc"]) or "<root>"
        parts.append(f"{location}: {item['msg']}")
    return "; ".join(parts)


def _repair_prompt(original: str, error: BaseException, bad_output: str) -> str:
    """Original prompt plus the error and the invalid answer, so the model can fix it."""
    shown = bad_output[:_MAX_BAD_OUTPUT_CHARS]
    return (
        f"{original}\n\nYour previous answer was invalid: {error}.\n"
        f"Previous answer:\n{shown}\n"
        "Return ONLY valid JSON matching the schema."
    )


async def complete_structured(  # noqa: UP047
    client: LLMClient, request: LLMRequest, schema: type[T]
) -> tuple[T, LLMResponse]:
    """Call the model and return a validated `schema` object plus the response that produced it.

    At most two calls: the first answer, and one repair if the first was invalid JSON or
    violated the schema. Errors from the repair are raised as they are.
    """
    response = await client.complete(request)
    try:
        return _parse(response.text, schema), response
    except EmptyOutputError:
        raise
    except InvalidOutputError as first_error:
        repair_request = request.model_copy(
            update={"prompt": _repair_prompt(request.prompt, first_error, response.text)}
        )
        repair_response = await client.complete(repair_request)
        return _parse(repair_response.text, schema), repair_response
