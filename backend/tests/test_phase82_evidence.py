"""Defensive regression checks for the retained evidence category errors."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.internship_evaluator import Reference
from app.services.internship_evidence_compatibility import compatible_criterion_evidence
from app.services.internship_final_ai import validate_synthesis
from phase82_benchmark import grading_package


@pytest.mark.parametrize(("requirement", "path", "excerpt", "format_"), [
    ("visible_empty_state", "client.js", "export const show = ({count}) => String(count);", "zip"),
    ("visible_empty_state", "client.js", "return '<p>0</p>';", "zip"),
    ("worked_calculation", "document", "Sort after excluding the blank record.", "document"),
    ("verification_result", "document", "I will test this before the review.", "document"),
    ("implementation", "README.md", "The program rejects invalid input.", "zip"),
])
def test_compatible_category_is_required(requirement, path, excerpt, format_):
    assert not compatible_criterion_evidence(requirement, [Reference(path=path, excerpt=excerpt)], format_)


def test_direct_worked_example_and_ui_are_eligible():
    assert compatible_criterion_evidence("worked_calculation", [
        Reference(path="document", excerpt="The median is 4.")], "document")
    assert compatible_criterion_evidence("visible_empty_state", [
        Reference(path="view.js", excerpt="return '<p>No results</p>';")], "zip")


def test_unrelated_ui_and_empty_word_do_not_jointly_prove_visible_empty_state():
    references = [Reference(path="view.js", excerpt="return '<p>Results</p>'"),
                  Reference(path="filter.js", excerpt="const empty = rows.length === 0;")]
    assert not compatible_criterion_evidence("visible_empty_state", references, "zip")


def test_synthesis_rejects_acknowledgement_as_prioritization():
    ref = "workplace:1:1"
    sources = {ref: {"scope": "workplace", "summary": "Explicitly acknowledged the requested action."}}
    clause = {"text": "Prioritized the change.", "basis": "acknowledgement", "evidence_refs": [ref],
              "scope": None, "sprints": None}
    finding = SimpleNamespace(model_dump=lambda **_: {"workplace_competencies": clause})
    with pytest.raises(ValueError, match="workplace_behaviour_from_acknowledgement"):
        validate_synthesis(finding, {"sources": sources}, {})
    clause["text"] = "The virtual workplace agent explicitly acknowledged the responsibility."
    with pytest.raises(ValueError, match="incorrect_acknowledgement_actor"):
        validate_synthesis(finding, {"sources": sources}, {})


def test_synthesis_requires_compatible_basis_in_each_cited_sprint():
    sources = {
        "workplace:1:1": {"scope": "workplace", "summary": "Explicitly acknowledged the requested action."},
        "workplace:2:1": {"scope": "workplace", "summary": "Reported a diagnosed blocker."},
    }
    clause = {"text": "Reported a blocker in two sprints.", "basis": "workplace_response",
              "evidence_refs": list(sources), "scope": None, "sprints": None}
    finding = SimpleNamespace(model_dump=lambda **_: {"workplace_competencies": clause})
    with pytest.raises(ValueError, match="incompatible_workplace_competencies_evidence_basis"):
        validate_synthesis(finding, {"sources": sources}, {})


def test_retained_failure_still_rejects_bad_scope_and_narrow_repair_passes():
    report = json.loads(Path(__file__).with_name("phase81_synthesis_refined_observations.json").read_text(encoding="utf8"))
    clause = report["requests"][-1]["candidate"]["workplace_competencies"]
    refs = clause["evidence_refs"]
    snapshot = {"sources": {ref: {"scope": "workplace", "summary": "Details were documented."} for ref in refs}}
    def run(item):
        finding = SimpleNamespace(model_dump=lambda **_: {"workplace_competencies": item})
        return validate_synthesis(finding, snapshot, {})
    with pytest.raises(ValueError, match="incorrect_workplace_competencies_evidence_scope"):
        run(clause.copy())
    repaired = run({"text": "The workplace record documents a response.", "evidence_refs": refs,
                    "basis": "workplace_response", "scope": None, "sprints": None})
    assert repaired["workplace_competencies"]["sprints"] == [1]


def test_blinded_benchmark_matches_frozen_file():
    package = grading_package()
    assert package == json.loads(Path(__file__).with_name("phase82_human_grading.json").read_text(encoding="utf8"))
    assert len({case["case_id"] for case in package["cases"]}) == 25
    assert all(case["human_judgment"]["outcome"] is None for case in package["cases"])
