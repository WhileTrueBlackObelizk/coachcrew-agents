"""Planner output: one sub-task with constraints per worker section."""

from pydantic import BaseModel, ConfigDict


class WorkerTask(BaseModel):
    """Instructions and constraints the planner hands to one worker."""

    model_config = ConfigDict(extra="forbid")

    instructions: str
    constraints: list[str] = []


class PlannerOutput(BaseModel):
    """The planner's split of the job into worker tasks."""

    model_config = ConfigDict(extra="forbid")

    tasks: dict[str, WorkerTask]  # keys: "training", "nutrition", "recovery"
    global_constraints: list[str] = []
