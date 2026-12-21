import pytest
from pydantic import ValidationError

from app.services.experimental_criterion_scoring import (
    CriterionCredit, CreditEvidence, FrozenRubric, aggregate, equal_rubric,
)
from phase8_benchmark import CASES, contract


@pytest.fixture
def sample():
    task, context, _ = contract(CASES[0])
    rubric = equal_rubric(task)
    excerpt = context["evidence"]["document"]
    evidence = (CreditEvidence(path="document", excerpt=excerpt),)
    return task, context["evidence"], rubric, evidence


def credit(key, percent, evidence, status=None):
    return CriterionCredit(criterion_id=key, status=status or ("passed" if percent == 100 else "unmet"),
                           credit_percent=percent, explanation="The cited evidence supports this level.",
                           missing=None if percent == 100 else "The required detail is incomplete.", evidence=evidence)


@pytest.mark.parametrize(("first", "second", "expected"), [(0, 0, 0), (100, 100, 100), (25, 50, 38), (75, 100, 88)])
def test_equal_weight_aggregation_and_half_up_rounding(sample, first, second, expected):
    task, evidence, rubric, refs = sample
    scores = (credit("mandatory", first, refs), credit("improvement", second, refs))
    assert aggregate(rubric, task, scores, evidence) == expected


def test_insufficient_evidence_yields_no_numeric_score(sample):
    task, evidence, rubric, refs = sample
    unknown = CriterionCredit(criterion_id="mandatory", status="insufficient", credit_percent=None,
                              explanation="Static evidence is inconclusive.", missing="A needed observation is unavailable.")
    assert aggregate(rubric, task, (unknown, credit("improvement", 100, refs)), evidence) is None


def test_rejects_duplicate_missing_and_fabricated_references(sample):
    task, evidence, rubric, refs = sample
    item = credit("mandatory", 100, refs)
    for values in ((item,), (item, item)):
        with pytest.raises(ValueError, match="exactly once"):
            aggregate(rubric, task, values, evidence)
    invented = (CreditEvidence(path="outside.py", excerpt="fabricated"),)
    with pytest.raises(ValueError, match="unavailable"):
        aggregate(rubric, task, (credit("mandatory", 100, invented), credit("improvement", 100, refs)), evidence)


def test_rejects_invalid_weights_and_changed_task(sample):
    task, evidence, rubric, refs = sample
    encoded = rubric.model_dump(mode="json")
    encoded["criteria"][0]["weight_units"] = 2
    encoded["total_weight_units"] = 3
    with pytest.raises(ValidationError, match="equal"):
        FrozenRubric.model_validate(encoded)
    changed = task.model_copy(update={"title": "Different task"})
    with pytest.raises(ValueError, match="frozen task"):
        aggregate(rubric, changed, (credit("mandatory", 100, refs), credit("improvement", 100, refs)), evidence)


@pytest.mark.parametrize("fields", [
    {"status": "passed", "credit_percent": 75, "missing": "something", "evidence": ()},
    {"status": "unmet", "credit_percent": 100, "missing": "something", "evidence": ()},
    {"status": "unmet", "credit_percent": 50, "missing": "something", "evidence": ()},
    {"status": "insufficient", "credit_percent": 0, "missing": "unknown", "evidence": ()},
    {"status": "unmet", "credit_percent": False, "missing": "unknown", "evidence": ()},
])
def test_rejects_contradictory_credit(fields):
    with pytest.raises(ValidationError):
        CriterionCredit(criterion_id="mandatory", explanation="Explanation", **fields)
