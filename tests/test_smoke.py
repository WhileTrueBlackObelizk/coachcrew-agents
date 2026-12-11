"""Smoke tests: the package imports and the CLI version command works."""

from typer.testing import CliRunner

import coachcrew
from coachcrew.cli import app


def test_version_is_string() -> None:
    assert isinstance(coachcrew.__version__, str)


def test_cli_version_command() -> None:
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.output.strip() == coachcrew.__version__
