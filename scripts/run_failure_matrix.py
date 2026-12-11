"""Run the real pipeline for every mode x worker x fault and print a Markdown status table.

Usage: uv run python scripts/run_failure_matrix.py [--out results/failure_matrix.md]

Only the fake provider is used, so no network and no cost. The table shows how the pipeline
reacts to faults; it says nothing about the quality of a real model.
"""

import argparse
import asyncio
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import PipelineResult, run_pipeline
from coachcrew.llm.chaos import AgentChaos, ChaosConfig, ChaosLLMClient, FaultType
from coachcrew.llm.factory import create_llm_client
from coachcrew.logging_setup import configure_logging
from coachcrew.models.profile import ClientProfile
from coachcrew.resilience.retry import RetryPolicy
from coachcrew.resilience.runner import AgentRuntime

PROFILE_PATH = Path("examples/profiles/beginner.json")
WORKERS = ("training", "nutrition", "recovery")
FAULTS: tuple[FaultType, ...] = (
    "timeout",
    "exception",
    "rate_limit",
    "invalid_json",
    "schema_violation",
    "empty",
    "slow",
)
AGENT_TIMEOUT_S = 0.05
RETRY_BASE_DELAY_S = 0.01
HANG_S = 1.0
SLOW_DELAY_S = 0.01
MAX_ATTEMPTS = 3


def _chaos_config(worker: str, fault: FaultType, *, permanent: bool) -> ChaosConfig:
    """Transient: first call of the primary fails. Permanent: every call of both models fails."""
    if permanent:
        spec = AgentChaos(fault=fault, probability=1.0, delay_seconds=SLOW_DELAY_S)
    else:
        spec = AgentChaos(fault=fault, fail_first_n=1, delay_seconds=SLOW_DELAY_S)
    return ChaosConfig(hang_seconds=HANG_S, apply_to_fallback=permanent, agents={worker: spec})


def _deps(config: ChaosConfig) -> GraphDeps:
    """Fake primary and fallback clients with chaos wrapped around them, and short timings."""
    settings = Settings(_env_file=None, llm_provider="fake")
    primary = ChaosLLMClient(create_llm_client(settings), config)
    fallback_inner = create_llm_client(settings, fallback=True)
    fallback = (
        ChaosLLMClient(fallback_inner, config) if config.apply_to_fallback else fallback_inner
    )
    runtime = AgentRuntime(
        primary_llm=primary,
        fallback_llm=fallback,
        retry_policy=RetryPolicy(max_attempts=MAX_ATTEMPTS, base_delay=RETRY_BASE_DELAY_S),
        timeout_seconds=AGENT_TIMEOUT_S,
    )
    return GraphDeps(runtime=runtime, llm=primary, settings=settings)


def _delivered(result: PipelineResult) -> str:
    """yes: every section present. partial: plan with a missing section. no: no plan."""
    if result.plan is None:
        return "no"
    if any(source == "unavailable" for source in result.plan.section_sources.values()):
        return "partial"
    return "yes"


async def _run_matrix(profile: ClientProfile) -> list[str]:
    """One table row per mode, worker and fault."""
    rows: list[str] = []
    for mode in ("transient", "permanent"):
        for worker in WORKERS:
            for fault in FAULTS:
                permanent = mode == "permanent"
                config = _chaos_config(worker, fault, permanent=permanent)
                run_id = f"{mode}-{worker}-{fault}"
                result = await run_pipeline(profile, _deps(config), run_id=run_id)
                record = result.report.agents[worker]
                rows.append(
                    f"| {mode} | {worker} | {fault} | {record.status} | {record.attempts} "
                    f"| {record.fallback_level} | {_delivered(result)} |"
                )
    return rows


def _git_commit() -> str:
    """Short hash of the checked-out commit, so the table can be traced back to the code."""
    completed = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
    )
    return completed.stdout.strip()


def _header(profile_path: Path) -> list[str]:
    """Lines that say when, with which code and settings the table was produced."""
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return [
        "# Failure matrix",
        "",
        f"- Date: {stamp}",
        f"- Git commit: {_git_commit()}",
        "- Provider: fake",
        f"- Profile: {profile_path}",
        f"- Agent timeout: {AGENT_TIMEOUT_S} s, retry base delay: {RETRY_BASE_DELAY_S} s, "
        f"max attempts per model: {MAX_ATTEMPTS}, hang fault: {HANG_S} s, "
        f"slow fault delay: {SLOW_DELAY_S} s",
        "- transient: first call of the primary model fails; permanent: every call of the "
        "primary and fallback model fails",
        "",
        "FakeLLM runs measure the pipeline logic, not model quality.",
        "",
        "| Mode | Worker | Fault | Final status | Attempts | Fallback level | Plan delivered |",
        "|---|---|---|---|---|---|---|",
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Print the failure matrix as Markdown.")
    parser.add_argument("--out", type=Path, default=None, help="Also write the table to this file.")
    args = parser.parse_args()

    configure_logging("ERROR")
    profile = ClientProfile.model_validate_json(PROFILE_PATH.read_text(encoding="utf-8"))
    rows = asyncio.run(_run_matrix(profile))
    text = "\n".join([*_header(PROFILE_PATH), *rows]) + "\n"
    print(text, end="")
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
