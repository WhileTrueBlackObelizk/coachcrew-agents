"""Command line interface (placeholder; the plan command is added in WP10)."""

import typer

from coachcrew import __version__

app = typer.Typer(help="CoachCrew: multi-agent training, nutrition and recovery plans.")


@app.callback()
def main() -> None:
    """CoachCrew command group."""


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)
