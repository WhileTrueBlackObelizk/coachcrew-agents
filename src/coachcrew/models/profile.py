"""Client profile: the input for one planning run (pseudonymous, no personal identifiers)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Goal = Literal["fat_loss", "muscle_gain", "endurance", "general_fitness"]
FitnessLevel = Literal["beginner", "intermediate", "advanced"]


def _normalize_entries(values: list[str]) -> list[str]:
    """Strip and lowercase entries, drop empty ones and duplicates (first occurrence wins)."""
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        item = value.strip().lower()
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


class ClientProfile(BaseModel):
    """Input data for one coaching plan. `notes` is free text and must never be logged."""

    model_config = ConfigDict(extra="forbid")

    client_id: str = Field(min_length=1, max_length=64)  # pseudonym only
    age: int = Field(ge=16, le=90)
    sex: Literal["female", "male", "other"] | None = None
    weight_kg: float = Field(ge=30, le=250)
    height_cm: float = Field(ge=120, le=230)
    goal: Goal
    fitness_level: FitnessLevel
    available_days: int = Field(ge=1, le=7)  # training days per week
    session_minutes: int = Field(default=60, ge=20, le=180)
    equipment: list[str] = []  # e.g. "dumbbells", "barbell", "bodyweight"
    limitations: list[str] = []  # known keys: "knee", "lower_back", "shoulder"
    dietary_preferences: list[
        str
    ] = []  # known keys: "vegetarian", "vegan", "lactose_free", "gluten_free"
    notes: str = ""  # free text; sensitive: NEVER log it

    @field_validator("equipment", "limitations", "dietary_preferences", mode="after")
    @classmethod
    def _normalize_lists(cls, values: list[str]) -> list[str]:
        """Normalize list entries so rules can compare plain lowercase keys."""
        return _normalize_entries(values)
