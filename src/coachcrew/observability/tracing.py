"""Optional LangSmith tracing, off by default.

LangGraph reads the LANGSMITH_* environment variables, so this module only sets them.

Install the optional extra first: `uv sync --extra tracing`. The key is never logged.
"""

import os

from coachcrew.config import Settings
from coachcrew.logging_setup import get_logger

logger = get_logger()


def configure_tracing(settings: Settings) -> bool:
    """Set the LangSmith environment variables when tracing is switched on. Return True if on."""
    if not settings.langsmith_tracing:
        return False
    key = settings.langsmith_api_key.get_secret_value() if settings.langsmith_api_key else ""
    if not key.strip():
        logger.warning("tracing_disabled", reason="LANGSMITH_TRACING is set but no API key")
        return False
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = key
    return True
