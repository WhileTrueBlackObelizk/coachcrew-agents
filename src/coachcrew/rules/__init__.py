"""Deterministic rules: pure functions that return rule violations for a plan."""

from coachcrew.rules.training_rules import check_training

__all__ = ["check_training"]
