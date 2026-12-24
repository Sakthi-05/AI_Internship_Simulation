"""Regression checks for the retained Phase 8 grounding failures."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.internship_defence_ai import validate_assessment
from app.services.internship_final_ai import validate_synthesis


def check(clause, sources):
    finding = SimpleNamespace(model_dump=lambda **_: {"implementation": clause})
    return validate_synthesis(finding, {"sources": sources}, {})


def test_single_sprint_reference_cannot_claim_across_sprints():
    retained = json.loads(Path(__file__).with_name("phase8_synthesis_followup.json").read_text(encoding="utf8"))
    historic = retained["requests"][-1]["candidate"]["learning"]
    sources = {"defence:2:2": {"scope": "technical", "sprint": 2}}
    with pytest.raises(ValueError, match="unsupported_cross_sprint_claim"):
        check(historic | {"scope": "single_sprint", "sprints": [2]}, sources)


def test_scope_cannot_add_uncited_sprint_and_real_pair_is_accepted():
    sources = {"technical:1:1": {"scope": "technical", "sprint": 1},
               "technical:3:1": {"scope": "technical", "sprint": 3}}
    clause = {"text": "Sprint 1 recorded setup checks. Sprint 3 recorded matching state across two views.",
              "scope": "cross_sprint", "sprints": [1, 3], "evidence_refs": list(sources)}
    assert check(clause, sources)["implementation"] == clause
    with pytest.raises(ValueError, match="incorrect_implementation_evidence_scope"):
        check(clause | {"evidence_refs": ["technical:1:1"]}, sources)
    with pytest.raises(ValueError, match="unsupported_cross_sprint_claim"):
        check(clause | {"text": "Sprints 1 through 3 demonstrated this pattern."}, sources)
    with pytest.raises(ValueError, match="unsupported_cross_sprint_claim"):
        check(clause | {"text": "The pattern continued throughout the internship."}, sources)


def test_generic_answer_is_rejected_as_demonstrated_even_when_cited():
    finding = SimpleNamespace(question_id="q1", status="demonstrated", strengths=[],
                              evidence_refs=["answer:q1"], answer_evidence_ids=[], answer_excerpts=[])
    result = SimpleNamespace(findings=[finding])
    with pytest.raises(ValueError, match="demonstrated_requires_specific_answer_evidence"):
        validate_assessment(result, {}, [{"id": "q1", "task_ref": "task:1"}], {"q1": "I tested edge cases."}, {})
