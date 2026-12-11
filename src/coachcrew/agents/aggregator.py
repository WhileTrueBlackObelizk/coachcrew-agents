"""Aggregator: merges the three worker results into one `FullPlan`. No LLM call."""

from typing import Any

from coachcrew.models.plan import SECTIONS, FullPlan, SectionSource, WorkerResult

# Sources that mean the section is not a model answer. The plan is marked as degraded for them.
DEGRADED_SOURCES: frozenset[SectionSource] = frozenset({"template", "unavailable"})


def _warning(section: str, source: SectionSource) -> str:
    """One short warning line for a degraded section."""
    if source == "template":
        return f"{section}: generated from template"
    return f"{section}: unavailable"


def aggregate(client_id: str, results: dict[str, WorkerResult]) -> FullPlan:
    """Copy each section into the plan. A section without a result is marked "unavailable"."""
    values: dict[str, Any] = {}
    sources: dict[str, SectionSource] = {}
    warnings: list[str] = []
    for section in SECTIONS:
        result = results.get(section)
        if result is None:
            sources[section] = "unavailable"
            values[section] = None
        else:
            sources[section] = result.source
            values[section] = getattr(result, section)
        if sources[section] in DEGRADED_SOURCES:
            warnings.append(_warning(section, sources[section]))

    return FullPlan(
        client_id=client_id,
        section_sources=sources,
        degraded=bool(warnings),
        warnings=warnings,
        **values,
    )
