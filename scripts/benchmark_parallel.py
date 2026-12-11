"""Compare the wall time of the parallel graph with a sequential run of the same LLM calls.

Usage: uv run python scripts/benchmark_parallel.py [--latency 0.2] [--runs 5]
       [--out results/benchmark_parallel.md]

Only the fake provider is used. Every LLM call sleeps for `--latency` seconds, so the numbers
show the effect of running the three workers in parallel. They are not measurements of a real
model. The Markdown output records the machine and the commit so the numbers can be traced.
"""

import argparse
import asyncio
import os
import platform
import statistics
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from coachcrew.agents.nutrition_worker import run_nutrition_worker
from coachcrew.agents.planner import run_planner
from coachcrew.agents.recovery_worker import run_recovery_worker
from coachcrew.agents.training_worker import run_training_worker
from coachcrew.config import Settings
from coachcrew.graph.deps import GraphDeps
from coachcrew.graph.run import run_pipeline
from coachcrew.llm.base import LLMClient
from coachcrew.llm.demo import demo_response
from coachcrew.llm.fake_client import FakeLLMClient
from coachcrew.logging_setup import configure_logging
from coachcrew.models.profile import ClientProfile

PROFILE_PATH = Path("examples/profiles/beginner.json")


def _graph_deps(latency: float) -> GraphDeps:
    """Deps for the real graph. The fake client answers after `latency` seconds per call."""
    llm = FakeLLMClient(default=demo_response, latency_s=latency)
    return GraphDeps(runtime=None, llm=llm, settings=Settings(_env_file=None))


async def _run_parallel(profile: ClientProfile, latency: float) -> float:
    """Wall time of one full graph run: planner first, then the three workers in parallel."""
    started = time.perf_counter()
    await run_pipeline(profile, _graph_deps(latency))
    return (time.perf_counter() - started) * 1000.0


async def _run_sequential(profile: ClientProfile, latency: float) -> float:
    """Wall time of the same LLM calls made one after another with one client."""
    llm: LLMClient = FakeLLMClient(default=demo_response, latency_s=latency)
    started = time.perf_counter()
    planner_output = await run_planner(llm, profile)
    await run_training_worker(llm, profile, planner_output.tasks["training"])
    await run_nutrition_worker(llm, profile, planner_output.tasks["nutrition"])
    await run_recovery_worker(llm, profile, planner_output.tasks["recovery"])
    return (time.perf_counter() - started) * 1000.0


def _git_commit() -> str:
    """Short hash of the checked-out commit."""
    completed = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
    )
    return completed.stdout.strip()


def _markdown(latency: float, runs: int, parallel: list[float], sequential: list[float]) -> str:
    """Render the benchmark as a Markdown report."""
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# Parallel vs sequential benchmark",
        "",
        f"- Machine: {platform.platform()}",
        f"- Processor: {platform.processor() or 'unknown'}",
        f"- CPU count: {os.cpu_count()}",
        f"- Python: {platform.python_version()}",
        f"- Date: {now}",
        f"- Git commit: {_git_commit()}",
        f"- Simulated latency per LLM call: {latency} s",
        f"- Runs: {runs}",
        "",
        "| Variant | Median wall time (ms) | All runs (ms) |",
        "|---|---|---|",
        _row("Parallel (real graph)", parallel),
        _row("Sequential (planner, then 3 workers)", sequential),
        "",
        "Simulated latency (FakeLLM), not a real model.",
        "",
    ]
    return "\n".join(lines)


def _row(label: str, values: list[float]) -> str:
    """One table row: the median and every single run."""
    runs = ", ".join(f"{value:.1f}" for value in values)
    return f"| {label} | {statistics.median(values):.1f} | {runs} |"


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark parallel vs sequential LLM calls.")
    parser.add_argument("--latency", type=float, default=0.2, help="Seconds per LLM call.")
    parser.add_argument("--runs", type=int, default=5, help="Runs per variant.")
    parser.add_argument(
        "--out", type=Path, default=Path("results/benchmark_parallel.md"), help="Markdown file."
    )
    args = parser.parse_args()
    configure_logging("WARNING", json=False)

    profile = ClientProfile.model_validate_json(PROFILE_PATH.read_text(encoding="utf-8"))
    parallel: list[float] = []
    sequential: list[float] = []
    for _ in range(args.runs):
        parallel.append(asyncio.run(_run_parallel(profile, args.latency)))
        sequential.append(asyncio.run(_run_sequential(profile, args.latency)))

    text = _markdown(args.latency, args.runs, parallel, sequential)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
