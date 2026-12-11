"""Command line interface: `coachcrew plan` runs the pipeline, `coachcrew graph` exports it."""

import asyncio
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from coachcrew import __version__
from coachcrew.config import get_settings
from coachcrew.graph.deps import build_deps
from coachcrew.graph.run import PipelineResult, run_pipeline
from coachcrew.graph.visualize import export_mermaid
from coachcrew.logging_setup import configure_logging
from coachcrew.models.plan import FullPlan
from coachcrew.models.profile import ClientProfile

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
) -> None:
    """Create a plan for one client profile."""
    if provider is not None and provider not in PROVIDERS:
        typer.echo(f"Unknown provider: {provider}", err=True)
        raise typer.Exit(2)
    profile = _load_profile(profile_path)
    settings = get_settings()
    if provider is not None:
        settings = settings.model_copy(update={"llm_provider": provider})
    configure_logging(settings.log_level)

    result = asyncio.run(run_pipeline(profile, build_deps(settings)))
    if as_json:
        typer.echo(result.model_dump_json(indent=2))
    else:
        _print_summary(result)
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


def _print_summary(result: PipelineResult) -> None:
    """Print the agent table, the verdict and a short plan summary with rich."""
    console = Console()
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
