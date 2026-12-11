from coachcrew.graph.state import merge_dicts, merge_records
from coachcrew.models.run_report import AgentRecord, AgentStatus


def _record(
    agent: str = "training",
    status: AgentStatus = AgentStatus.OK,
    attempts: int = 1,
    duration_ms: float = 10.0,
    errors: list[str] | None = None,
) -> AgentRecord:
    return AgentRecord(
        agent=agent,
        status=status,
        attempts=attempts,
        duration_ms=duration_ms,
        errors=errors or [],
    )


def test_merge_dicts_handles_none_and_empty() -> None:
    assert merge_dicts(None, None) == {}
    assert merge_dicts(None, {"a": 1}) == {"a": 1}
    assert merge_dicts({"a": 1}, None) == {"a": 1}
    assert merge_dicts({}, {}) == {}


def test_merge_dicts_keeps_other_keys_and_right_wins_on_overlap() -> None:
    merged = merge_dicts({"a": 1, "b": 2}, {"b": 3, "c": 4})

    assert merged == {"a": 1, "b": 3, "c": 4}


def test_merge_dicts_does_not_change_its_inputs() -> None:
    left = {"a": 1}
    merge_dicts(left, {"b": 2})

    assert left == {"a": 1}


def test_merge_records_handles_none_and_keeps_new_keys() -> None:
    assert merge_records(None, None) == {}
    record = _record()
    assert merge_records(None, {"training": record}) == {"training": record}
    assert merge_records({"training": record}, None) == {"training": record}


def test_merge_records_sums_attempts_and_duration_for_same_agent() -> None:
    first = _record(attempts=1, duration_ms=10.0)
    second = _record(attempts=2, duration_ms=5.5)

    merged = merge_records({"training": first}, {"training": second})

    assert merged["training"].attempts == 3
    assert merged["training"].duration_ms == 15.5


def test_merge_records_concatenates_errors_and_takes_right_status() -> None:
    first = _record(status=AgentStatus.FAILED, errors=["LLMError: boom"])
    second = _record(status=AgentStatus.RETRIED_OK, errors=["LLMTimeoutError: slow"])

    merged = merge_records({"training": first}, {"training": second})

    assert merged["training"].errors == ["LLMError: boom", "LLMTimeoutError: slow"]
    assert merged["training"].status == AgentStatus.RETRIED_OK


def test_merge_records_keeps_agents_apart() -> None:
    merged = merge_records(
        {"training": _record(agent="training")},
        {"nutrition": _record(agent="nutrition", attempts=3)},
    )

    assert set(merged) == {"training", "nutrition"}
    assert merged["nutrition"].attempts == 3
