import pytest

from coachcrew.resilience.errors import AgentFailedError, LLMConnectionError
from coachcrew.resilience.fallback import FallbackLevelName, FallbackStep, run_fallback_chain


def make_step(
    level: FallbackLevelName,
    order: list[str],
    result: str | None = None,
    error: Exception | None = None,
) -> FallbackStep[str]:
    """Build a step that records its name in `order` and then returns or raises."""

    async def run() -> str:
        order.append(level)
        if error is not None:
            raise error
        assert result is not None
        return result

    return FallbackStep(level=level, run=run)


async def test_primary_ok_skips_fallbacks() -> None:
    order: list[str] = []
    steps = [
        make_step("primary", order, result="plan"),
        make_step("fallback_model", order, result="small"),
        make_step("template", order, result="template"),
    ]

    result = await run_fallback_chain(steps)

    assert result.value == "plan"
    assert result.level == "primary"
    assert result.errors == []
    assert order == ["primary"]


async def test_primary_fails_fallback_model_ok() -> None:
    order: list[str] = []
    steps = [
        make_step("primary", order, error=LLMConnectionError("down")),
        make_step("fallback_model", order, result="small"),
        make_step("template", order, result="template"),
    ]

    result = await run_fallback_chain(steps)

    assert result.value == "small"
    assert result.level == "fallback_model"
    assert len(result.errors) == 1
    assert isinstance(result.errors[0], LLMConnectionError)
    assert order == ["primary", "fallback_model"]


async def test_primary_and_fallback_fail_template_ok() -> None:
    order: list[str] = []
    steps = [
        make_step("primary", order, error=LLMConnectionError("down")),
        make_step("fallback_model", order, error=ValueError("bad")),
        make_step("template", order, result="template"),
    ]

    result = await run_fallback_chain(steps)

    assert result.value == "template"
    assert result.level == "template"
    assert len(result.errors) == 2
    assert order == ["primary", "fallback_model", "template"]


async def test_all_levels_fail_raises_agent_failed() -> None:
    order: list[str] = []
    steps = [
        make_step("primary", order, error=LLMConnectionError("first")),
        make_step("fallback_model", order, error=ValueError("second")),
        make_step("template", order, error=RuntimeError("last problem")),
    ]

    with pytest.raises(AgentFailedError) as info:
        await run_fallback_chain(steps)

    assert info.value.agent == ""
    assert str(info.value) == "all fallback levels failed: RuntimeError: last problem"
    assert order == ["primary", "fallback_model", "template"]


async def test_empty_steps_raises_value_error() -> None:
    with pytest.raises(ValueError):
        await run_fallback_chain([])
