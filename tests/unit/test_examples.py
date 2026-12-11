"""Every example profile must validate as a ClientProfile."""

from pathlib import Path

import pytest

from coachcrew.models import ClientProfile

PROFILE_DIR = Path(__file__).resolve().parents[2] / "examples" / "profiles"
PROFILE_FILES = sorted(PROFILE_DIR.glob("*.json"))


def test_example_profiles_exist() -> None:
    assert len(PROFILE_FILES) >= 4


@pytest.mark.parametrize("path", PROFILE_FILES, ids=lambda p: p.name)
def test_example_profile_validates(path: Path) -> None:
    profile = ClientProfile.model_validate_json(path.read_text(encoding="utf-8"))
    assert profile.client_id.startswith("demo-")
