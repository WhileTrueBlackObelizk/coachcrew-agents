"""Command line interface: `coachcrew plan` runs the pipeline, `coachcrew graph` exports it."""

import asyncio
import uuid
from pathlib import Path
from typing import Annotated

import typer
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from coachcrew import __version__
from coachcrew.config import get_settings
from coachcrew.graph.approval import ApprovalDecision
from coachcrew.graph.deps import GraphDeps, build_deps
from coachcrew.graph.run import (
    PipelineResult,
    resume_pipeline,
    run_pipeline,
    start_pipeline_with_approval,
)
from coachcrew.graph.visualize import export_mermaid
from coachcrew.llm.chaos import ChaosConfig, load_chaos_config
from coachcrew.logging_setup import configure_logging
from coachcrew.models.plan import FullPlan
from coachcrew.models.profile import ClientProfile
from coachcrew.observability.report_writer import write_run_report
from coachcrew.observability.tracing import configure_tracing
from coachcrew.resilience.errors import ConfigurationError

PROVIDERS: tuple[str, ...] = ("fake", "ollama", "anthropic", "openai")

app = typer.Typer(help="CoachCrew: multi-agent training, nutrition and recovery plans.")


@app.callback()
def main() -> None:
    """CoachCrew command group."""


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def plan(
    profile_path: Annotated[Path, typer.Argument(help="Client profile as JSON.")],
    provider: Annotated[
        str | None, typer.Option(help="Override LLM_PROVIDER: fake, ollama, anthropic, openai.")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print only the result as JSON.")] = False,
    chaos: Annotated[
        Path | None, typer.Option(help="YAML file with fault injection settings (chaos mode).")
    ] = None,
    save: Annotated[
        bool, typer.Option("--save/--no-save", help="Write the run report JSON to runs/.")
    ] = True,
    approve: Annotated[
        bool, typer.Option("--approve", help="Ask for approval of the plan before it is released.")
    ] = False,
) -> None:
    """Create a plan for one client profile."""
    if provider is not None and provider not in PROVIDERS:
        typer.echo(f"Unknown provider: {provider}", err=True)
        raise typer.Exit(2)
    if approve and as_json:
        typer.echo("--approve cannot be combined with --json (the prompt needs stdout)", err=True)
        raise typer.Exit(2)
    profile = _load_profile(profile_path)
    chaos_config = _load_chaos(chaos) if chaos is not None else None
    settings = get_settings()
    if provider is not None:
        settings = settings.model_copy(update={"llm_provider": provider})
    configure_logging(settings.log_level)
    configure_tracing(settings)

    deps = build_deps(settings, chaos=chaos_config)
    if approve:
        approved_result = _plan_with_approval(profile, deps)
        if approved_result is None:
            raise typer.Exit(1)
        result = approved_result
    else:
        result = asyncio.run(run_pipeline(profile, deps))
    if as_json:
        typer.echo(result.model_dump_json(indent=2))
    else:
        _print_summary(result, chaos_config)
    if save:
        saved = write_run_report(result, settings.runs_dir)
        # In --json mode the path goes to stderr so stdout stays valid JSON.
        typer.echo(f"Run report saved: {saved}", err=as_json)
    raise typer.Exit(0 if result.report.success else 1)


@app.command()
def graph(
    out: Annotated[Path, typer.Option(help="Where to write the Mermaid file.")] = Path(
        "docs/graph.mmd"
    ),
) -> None:
    """Export the agent graph as a Mermaid diagram."""
    export_mermaid(out)
    typer.echo(f"Wrote {out}")


def _plan_with_approval(profile: ClientProfile, deps: GraphDeps) -> PipelineResult | None:
    """Run the plan, show it, ask the reviewer, then finish the run. None if no plan was made."""
    checkpointer = InMemorySaver()
    thread_id = uuid.uuid4().hex
    payload = asyncio.run(start_pipeline_with_approval(profile, deps, checkpointer, thread_id))
    if not payload["interrupted"]:
        typer.echo(f"Run failed: {payload.get('error') or 'no plan produced'}", err=True)
        return None
    console = Console()
    _print_plan_summary(console, FullPlan.model_validate(payload["plan"]))
    approved = typer.confirm("Approve this plan?", default=False)
    decision = ApprovalDecision(approved=approved)
    return asyncio.run(resume_pipeline(decision, deps, checkpointer, thread_id))


def _load_profile(path: Path) -> ClientProfile:
    """Read and validate the profile. Exit 2 with readable errors if it is not valid."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        typer.echo(f"Cannot read profile file: {path}", err=True)
        raise typer.Exit(2) from None
    try:
        return ClientProfile.model_validate_json(raw)
    except ValidationError as exc:
        typer.echo(f"Invalid profile {path}:", err=True)
        for error in exc.errors():
            location = ".".join(str(part) for part in error["loc"]) or "(root)"
            typer.echo(f"  {location}: {error['msg']}", err=True)
        raise typer.Exit(2) from None


def _load_chaos(path: Path) -> ChaosConfig:
    """Read the chaos YAML. Exit 2 with the reason if the file is missing or invalid."""
    try:
        return load_chaos_config(path)
    except ConfigurationError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from None


def _print_summary(result: PipelineResult, chaos: ChaosConfig | None = None) -> None:
    """Print the agent table, the verdict and a short plan summary with rich."""
    console = Console()
    if chaos is not None:
        affected = len(chaos.agents) if chaos.enabled else 0
        console.print(f"Chaos mode: {affected} agent(s) affected (seed={chaos.seed})")
    report = result.report
    table = Table(title="Agents")
    for column in ("Agent", "Status", "Attempts", "Duration ms", "Fallback", "Errors"):
        table.add_column(column)
    for name, record in report.agents.items():
        table.add_row(
            name,
            str(record.status),
            str(record.attempts),
            f"{record.duration_ms:.1f}",
            record.fallback_level,
            "; ".join(record.errors),
        )
    console.print(table)

    verdict = report.verdict
    if verdict is not None:
        console.print(
            f"Verdict: {verdict.decision} (round {verdict.round}, "
            f"{len(verdict.violations)} violation(s))"
        )
    if result.plan is None:
        console.print(f"[red]Run failed:[/red] {report.error or 'no plan produced'}")
        return
    _print_plan_summary(console, result.plan)
    console.print(f"Success: {report.success}, degraded: {report.degraded}")


def _print_plan_summary(console: Console, plan: FullPlan) -> None:
    """Show training days per week, kcal target, rest days and where each section came from."""
    if plan.training is not None and plan.training.weeks:
        training_days = sum(1 for day in plan.training.weeks[0].days if not day.is_rest_day)
        console.print(f"Training days per week: {training_days}")
    if plan.nutrition is not None:
        console.print(f"Daily kcal target: {plan.nutrition.daily_kcal_target}")
    if plan.recovery is not None:
        console.print(f"Rest days per week: {plan.recovery.rest_days_per_week}")
    sources = ", ".join(f"{name}={source}" for name, source in plan.section_sources.items())
    console.print(f"Section sources: {sources or 'none'}")
