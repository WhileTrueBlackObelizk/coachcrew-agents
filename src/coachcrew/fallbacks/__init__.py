"""Rule-based fallback templates, one per worker section.

The templates are deterministic and need no LLM. For a valid profile they pass the deterministic
rules, so they are safe to use when a model fails.
"""

from collections.abc import Callable

from pydantic import BaseModel

from coachcrew.fallbacks.nutrition_template import nutrition_template
from coachcrew.fallbacks.recovery_template import recovery_template
from coachcrew.fallbacks.training_template import training_template
from coachcrew.models.profile import ClientProfile

__all__ = [
    "TEMPLATES",
    "nutrition_template",
    "recovery_template",
    "training_template",
]

TEMPLATES: dict[str, Callable[[ClientProfile], BaseModel]] = {
    "training": training_template,
    "nutrition": nutrition_template,
    "recovery": recovery_template,
}
