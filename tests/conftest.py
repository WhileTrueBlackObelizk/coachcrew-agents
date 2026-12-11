"""Shared pytest fixtures."""

from collections.abc import Iterator

import pytest
import structlog


@pytest.fixture(autouse=True)
def _reset_logging() -> Iterator[None]:
    """CLI tests configure structlog with a stream that is closed afterwards; reset for every test."""
    structlog.reset_defaults()
    yield
    structlog.reset_defaults()
