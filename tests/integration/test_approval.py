"""Human approval: pause at the approval step, then approve, reject or resume another thread."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from coachcrew.config import Settings
from coachcrew.graph.approval import ApprovalDecision
from coachcrew.graph.build import build_graph
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import resume_pipeline, start_pipeline_with_approval
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from tests.factories import make_profile


def _deps(llm: FakeLLMClient) -> GraphDeps:
    return GraphDeps(runtime=None, llm=llm, settings=Settings(_env_file=None))


async def test_start_pauses_with_the_plan_and_no_final_result() -> None:
    llm = FakeLLMClient(default=demo_response)
    checkpointer = InMemorySaver()

    payload = await start_pipeline_with_approval(make_profile(), _deps(llm), checkpointer, "pause")

    assert payload["interrupted"] is True
    assert payload["plan"]["client_id"] == "client-test"
    assert payload["plan"]["training"] is not None
    assert payload["verdict"]["decision"] == "accepted"
    assert len(llm.calls) == 4  # planner + three workers, all before the pause


async def test_approved_resume_releases_the_plan() -> None:
    llm = FakeLLMClient(default=demo_response)
    deps = _deps(llm)
    checkpointer = InMemorySaver()
    await start_pipeline_with_approval(make_profile(), deps, checkpointer, "approve")

    result = await resume_pipeline(ApprovalDecision(approved=True), deps, checkpointer, "approve")

    assert result.report.success is True
    assert result.report.approved is True
    assert result.report.error is None
    assert result.plan is not None
    assert len(llm.calls) == 4  # resuming does not call the LLM again


async def test_rejected_resume_fails_with_the_comment() -> None:
    llm = FakeLLMClient(default=demo_response)
    deps = _deps(llm)
    checkpointer = InMemorySaver()
    await start_pipeline_with_approval(make_profile(), deps, checkpointer, "reject")

    decision = ApprovalDecision(approved=False, reviewer="trainer", comment="too many sessions")
    result = await resume_pipeline(decision, deps, checkpointer, "reject")

    assert result.report.success is False
    assert result.report.approved is False
    assert result.report.error is not None
    assert "too many sessions" in result.report.error


async def test_two_threads_are_independent() -> None:
    llm = FakeLLMClient(default=demo_response)
    deps = _deps(llm)
    checkpointer = InMemorySaver()
    await start_pipeline_with_approval(make_profile(), deps, checkpointer, "thread-a")
    await start_pipeline_with_approval(make_profile(), deps, checkpointer, "thread-b")

    rejected = await resume_pipeline(
        ApprovalDecision(approved=False), deps, checkpointer, "thread-a"
    )
    approved = await resume_pipeline(
        ApprovalDecision(approved=True), deps, checkpointer, "thread-b"
    )

    assert rejected.report.approved is False
    assert approved.report.approved is True
    assert approved.report.success is True


async def test_resuming_a_finished_thread_raises() -> None:
    llm = FakeLLMClient(default=demo_response)
    deps = _deps(llm)
    checkpointer = InMemorySaver()
    await start_pipeline_with_approval(make_profile(), deps, checkpointer, "once")
    await resume_pipeline(ApprovalDecision(approved=True), deps, checkpointer, "once")

    with pytest.raises(ValueError, match="no paused approval"):
        await resume_pipeline(ApprovalDecision(approved=True), deps, checkpointer, "once")


async def test_resuming_an_unknown_thread_raises() -> None:
    deps = _deps(FakeLLMClient(default=demo_response))

    with pytest.raises(ValueError, match="no paused approval"):
        await resume_pipeline(ApprovalDecision(approved=True), deps, InMemorySaver(), "missing")


async def test_planner_failure_does_not_pause() -> None:
    llm = FakeLLMClient()  # no script and no default: every call fails
    checkpointer = InMemorySaver()

    payload = await start_pipeline_with_approval(make_profile(), _deps(llm), checkpointer, "broken")

    assert payload["interrupted"] is False
    assert payload["error"]


def test_approval_needs_a_checkpointer() -> None:
    with pytest.raises(ValueError, match="checkpointer"):
        build_graph(_deps(FakeLLMClient(default=demo_response)), with_approval=True)
