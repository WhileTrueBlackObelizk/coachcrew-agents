"""Rule-based training template: a 4-week plan built only from profile fields.

Used when the LLM is unavailable. It is a generic educational template, not training advice.
For every valid profile it passes `check_training` and `check_limitations`.
"""

from dataclasses import dataclass

from coachcrew.models.plan import Exercise, TrainingDay, TrainingPlan, TrainingWeek
from coachcrew.models.profile import ClientProfile
from coachcrew.rules.safety_rules import LIMITATION_EXCLUDED_TAGS

BODYWEIGHT = "bodyweight"  # always available, even if the profile lists no equipment
WEEK_COUNT = 4
DAYS_PER_WEEK = 7
MAX_TRAINING_DAYS = 6  # at least one rest day per week
EXERCISES_PER_DAY = 3

# Training-day numbers (1..7) for each number of training days. The other days are rest days.
DAY_PATTERNS: dict[int, tuple[int, ...]] = {
    1: (1,),
    2: (1, 4),
    3: (1, 3, 5),
    4: (1, 2, 4, 5),
    5: (1, 2, 3, 5, 6),
    6: (1, 2, 3, 4, 5, 6),
}

# Sets per exercise in each week: a short build-up, then a deload in week 4.
SETS_BY_WEEK: dict[int, int] = {1: 2, 2: 3, 3: 3, 4: 2}


@dataclass(frozen=True)
class LibraryExercise:
    """An exercise in the built-in library. `equipment` is a key of `ClientProfile.equipment`."""

    name: str
    equipment: str
    reps: str
    rest_seconds: int
    tags: tuple[str, ...] = ()


# The tags match the keys of LIMITATION_EXCLUDED_TAGS, so limitations filter this list.
EXERCISE_LIBRARY: tuple[LibraryExercise, ...] = (
    LibraryExercise("Push-up", BODYWEIGHT, "8-12", 60),
    LibraryExercise("Glute bridge", BODYWEIGHT, "10-15", 60),
    LibraryExercise("Bird dog", BODYWEIGHT, "8-10 per side", 45),
    LibraryExercise("Plank", BODYWEIGHT, "20-40 s", 45),
    LibraryExercise("Bodyweight squat", BODYWEIGHT, "10-15", 60, ("knee_load_high",)),
    LibraryExercise("Pike push-up", BODYWEIGHT, "6-10", 60, ("overhead",)),
    LibraryExercise("Goblet squat", "dumbbells", "8-10", 90, ("knee_load_high",)),
    LibraryExercise("Dumbbell row", "dumbbells", "10-12", 60),
    LibraryExercise("Dumbbell floor press", "dumbbells", "8-12", 75),
    LibraryExercise("Dumbbell Romanian deadlift", "dumbbells", "8-10", 90, ("spine_load_high",)),
    LibraryExercise("Dumbbell shoulder press", "dumbbells", "8-10", 75, ("overhead",)),
    LibraryExercise("Band pull-apart", "resistance_bands", "12-15", 45),
    LibraryExercise("Band row", "resistance_bands", "10-12", 60),
    LibraryExercise("Barbell bench press", "barbell", "6-8", 120),
    LibraryExercise(
        "Barbell back squat", "barbell", "5-8", 120, ("knee_load_high", "spine_load_high")
    ),
    LibraryExercise("Barbell deadlift", "barbell", "5-6", 150, ("spine_load_high",)),
)


def _usable_exercises(profile: ClientProfile) -> list[LibraryExercise]:
    """Exercises the client has equipment for and that avoid the client's limitations.

    "Plank" has no tags and needs only bodyweight, so this list is never empty.
    """
    available = {BODYWEIGHT, *profile.equipment}
    excluded: set[str] = set()
    for limitation in profile.limitations:
        excluded |= LIMITATION_EXCLUDED_TAGS.get(limitation, set())
    return [
        exercise
        for exercise in EXERCISE_LIBRARY
        if exercise.equipment in available and not excluded & set(exercise.tags)
    ]


def _exercise(library: LibraryExercise, sets: int) -> Exercise:
    return Exercise(
        name=library.name,
        sets=sets,
        reps=library.reps,
        rest_seconds=library.rest_seconds,
        tags=list(library.tags),
    )


def _training_day(
    day_number: int, slot: int | None, usable: list[LibraryExercise], sets: int
) -> TrainingDay:
    """A rest day when `slot` is None. Otherwise pick exercises from `usable`, rotated by slot."""
    if slot is None:
        return TrainingDay(day=day_number, is_rest_day=True, focus="Rest")
    count = min(EXERCISES_PER_DAY, len(usable))
    exercises = [_exercise(usable[(slot + k) % len(usable)], sets) for k in range(count)]
    return TrainingDay(day=day_number, is_rest_day=False, focus="Full body", exercises=exercises)


def training_template(profile: ClientProfile) -> TrainingPlan:
    """Build a 4-week plan with `min(available_days, 6)` training days per week."""
    pattern = DAY_PATTERNS[min(profile.available_days, MAX_TRAINING_DAYS)]
    usable = _usable_exercises(profile)
    weeks: list[TrainingWeek] = []
    for week_number in range(1, WEEK_COUNT + 1):
        sets = SETS_BY_WEEK[week_number]
        days: list[TrainingDay] = []
        for day_number in range(1, DAYS_PER_WEEK + 1):
            slot = pattern.index(day_number) if day_number in pattern else None
            days.append(_training_day(day_number, slot, usable, sets))
        weeks.append(TrainingWeek(week=week_number, days=days))
    return TrainingPlan(weeks=weeks, notes="Generic educational template, not training advice.")
