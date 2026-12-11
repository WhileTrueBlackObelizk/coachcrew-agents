from coachcrew.agents.aggregator import aggregate
from coachcrew.models.plan import WorkerResult
from tests.factories import make_nutrition_plan, make_recovery_plan, make_training_plan


def _all_llm() -> dict[str, WorkerResult]:
    return {
        "training": WorkerResult(section="training", source="llm", training=make_training_plan()),
        "nutrition": WorkerResult(
            section="nutrition", source="llm", nutrition=make_nutrition_plan()
        ),
        "recovery": WorkerResult(section="recovery", source="llm", recovery=make_recovery_plan()),
    }


def test_all_sections_from_llm_is_not_degraded() -> None:
    plan = aggregate("client-test", _all_llm())

    assert plan.client_id == "client-test"
    assert plan.training is not None
    assert plan.nutrition is not None
    assert plan.recovery is not None
    assert plan.section_sources == {"training": "llm", "nutrition": "llm", "recovery": "llm"}
    assert plan.degraded is False
    assert plan.warnings == []


def test_missing_section_is_unavailable_and_degraded() -> None:
    results = _all_llm()
    del results["nutrition"]

    plan = aggregate("client-test", results)

    assert plan.nutrition is None
    assert plan.section_sources["nutrition"] == "unavailable"
    assert plan.degraded is True
    assert plan.warnings == ["nutrition: unavailable"]


def test_template_section_keeps_value_and_warns() -> None:
    results = _all_llm()
    results["recovery"] = WorkerResult(
        section="recovery", source="template", recovery=make_recovery_plan()
    )

    plan = aggregate("client-test", results)

    assert plan.recovery is not None
    assert plan.section_sources["recovery"] == "template"
    assert plan.degraded is True
    assert plan.warnings == ["recovery: generated from template"]


def test_fallback_model_section_is_not_degraded() -> None:
    results = _all_llm()
    results["training"] = WorkerResult(
        section="training", source="fallback_model", training=make_training_plan()
    )

    plan = aggregate("client-test", results)

    assert plan.section_sources["training"] == "fallback_model"
    assert plan.degraded is False
    assert plan.warnings == []
