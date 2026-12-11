"""Plan models: training, nutrition and recovery sections and the assembled full plan."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Section = Literal["training", "nutrition", "recovery"]
SECTIONS: tuple[Section, ...] = ("training", "nutrition", "recovery")
SectionSource = Literal["llm", "fallback_model", "template", "unavailable"]


class Exercise(BaseModel):
    """One exercise inside a training session."""

    model_config = ConfigDict(extra="forbid")

    name: str
    sets: int = Field(ge=1, le=10)
    reps: str
    rest_seconds: int = Field(ge=0, le=600)
    tags: list[str] = []  # rules use: "knee_load_high", "spine_load_high", "overhead"


class TrainingDay(BaseModel):
    """One day of the training week; rest days have no exercises."""

    model_config = ConfigDict(extra="forbid")

    day: int = Field(ge=1, le=7)
    is_rest_day: bool
    focus: str = ""
    exercises: list[Exercise] = []


class TrainingWeek(BaseModel):
    """One week of the four-week training block."""

    model_config = ConfigDict(extra="forbid")

    week: int = Field(ge=1, le=4)
    days: list[TrainingDay]


class TrainingPlan(BaseModel):
    """Four-week training block produced by the training worker."""

    model_config = ConfigDict(extra="forbid")

    weeks: list[TrainingWeek]
    notes: str = ""


class Meal(BaseModel):
    """One sample meal with its macros and diet tags."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str = ""
    kcal: int = Field(ge=0, le=3000)
    protein_g: float
    carbs_g: float
    fat_g: float
    tags: list[str] = []  # rules use: "meat", "fish", "dairy", "egg", "gluten"


class NutritionPlan(BaseModel):
    """Daily nutrition targets with sample meals."""

    model_config = ConfigDict(extra="forbid")

    daily_kcal_target: int
    protein_g: float
    carbs_g: float
    fat_g: float
    sample_meals: list[Meal]
    notes: str = ""


class MobilityRoutine(BaseModel):
    """One mobility or recovery routine."""

    model_config = ConfigDict(extra="forbid")

    name: str
    minutes: int = Field(ge=1, le=90)
    focus_areas: list[str] = []


class RecoveryPlan(BaseModel):
    """Rest, sleep and mobility guidance."""

    model_config = ConfigDict(extra="forbid")

    rest_days_per_week: int = Field(ge=0, le=7)
    sleep_hours_target: float = Field(ge=5, le=12)
    mobility_routines: list[MobilityRoutine]
    deload_week: int | None = None
    notes: str = ""


class WorkerResult(BaseModel):
    """Output of one worker agent: the section it produced and where it came from."""

    model_config = ConfigDict(extra="forbid")

    section: Section
    source: SectionSource
    training: TrainingPlan | None = None
    nutrition: NutritionPlan | None = None
    recovery: RecoveryPlan | None = None

    @model_validator(mode="after")
    def _check_section_is_set(self) -> "WorkerResult":
        """The field named by `section` must be filled unless the worker was unavailable."""
        if self.source != "unavailable" and getattr(self, self.section) is None:
            raise ValueError(f"section '{self.section}' is missing for source '{self.source}'")
        return self


class FullPlan(BaseModel):
    """The assembled plan for one client; missing sections are None."""

    model_config = ConfigDict(extra="forbid")

    client_id: str
    training: TrainingPlan | None = None
    nutrition: NutritionPlan | None = None
    recovery: RecoveryPlan | None = None
    section_sources: dict[str, SectionSource] = {}
    degraded: bool = False
    warnings: list[str] = []
