"""Tests for the ClientProfile model."""

import pytest
from pydantic import ValidationError

from coachcrew.models import ClientProfile


def _valid(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "client_id": "demo-01",
        "age": 30,
        "weight_kg": 75.0,
        "height_cm": 180.0,
        "goal": "general_fitness",
        "fitness_level": "beginner",
        "available_days": 3,
    }
    data.update(overrides)
    return data


def test_valid_profile_uses_defaults() -> None:
    profile = ClientProfile.model_validate(_valid())
    assert profile.session_minutes == 60
    assert profile.equipment == []
    assert profile.limitations == []
    assert profile.dietary_preferences == []
    assert profile.notes == ""
    assert profile.sex is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"age": 15},
        {"age": 91},
        {"available_days": 0},
        {"available_days": 8},
        {"weight_kg": 10},
        {"height_cm": 100},
        {"session_minutes": 19},
        {"client_id": ""},
        {"client_id": "x" * 65},
        {"goal": "bulk"},
        {"fitness_level": "expert"},
    ],
)
def test_out_of_bounds_values_are_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ClientProfile.model_validate(_valid(**overrides))


def test_bounds_are_inclusive() -> None:
    profile = ClientProfile.model_validate(_valid(age=16, available_days=7, weight_kg=30))
    assert profile.age == 16
    assert profile.available_days == 7
    assert profile.weight_kg == 30


def test_list_entries_are_stripped_lowercased_and_deduplicated() -> None:
    profile = ClientProfile.model_validate(
        _valid(
            equipment=[" Dumbbells ", "barbell", "DUMBBELLS", ""],
            limitations=["Knee", "knee ", "Lower_Back"],
            dietary_preferences=[" Vegan", "vegan"],
        )
    )
    assert profile.equipment == ["dumbbells", "barbell"]
    assert profile.limitations == ["knee", "lower_back"]
    assert profile.dietary_preferences == ["vegan"]


def test_extra_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ClientProfile.model_validate(_valid(shoe_size=42))
