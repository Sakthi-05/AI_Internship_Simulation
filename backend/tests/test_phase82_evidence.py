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


def test_final_contract_enforces_native_and_canonical_citation_limits():
    from pydantic import ValidationError
    from app.services.ai.ai_service import compact_wire_schema
    from app.services.internship_final_ai import Finding, synthesis_contract

    snapshot = {"role": "backend_developer", "tasks": [], "reviews": [], "sources": {
        "workplace:1:1": {"scope": "workplace", "summary": "Explicitly acknowledged the request.",
                          "competencies": ["communication"]},
        "learning:1:1": {"scope": "learning", "summary": "Explained a change in approach.",
                         "dimension": "critical_thinking", "state": "improving"},
    }}
    schema, context, eligible = synthesis_contract(snapshot)
    native = compact_wire_schema(schema, array_bounds=True)
    assert native["$defs"]["Finding"]["properties"]["evidence_refs"]["maxItems"] == 5
    assert context["section_evidence_by_basis"]["workplace_competencies"] == {"acknowledgement": ["workplace:1:1"]}
    assert context["section_evidence_by_basis"]["critical_thinking"] == {"documented_progress": ["learning:1:1"]}
    for basis, refs, error in (
        ("explanation", ["learning:1:1"], "incompatible_critical_thinking_evidence_basis"),
        ("documented_progress", ["workplace:1:1"], "unsupported_critical_thinking_reference"),
        ("documented_progress", ["learning:1:1", "learning:1:1"], "unsupported_critical_thinking_reference"),
    ):
        finding = Finding(text="Explained a change in approach.", basis=basis, evidence_refs=refs)
        with pytest.raises(ValueError, match=error):
            validate_synthesis(SimpleNamespace(model_dump=lambda **_: {
                "workplace_competencies": {"text": "The student acknowledged the request.", "basis": "acknowledgement",
                                            "evidence_refs": ["workplace:1:1"], "scope": None, "sprints": None},
                "critical_thinking": finding.model_dump(),
            }), snapshot, eligible, require_basis=True)
    with pytest.raises(ValidationError, match="too_long"):
        Finding(text="A finding.", evidence_refs=[f"technical:1:{n}" for n in range(6)])
    snapshot["sources"].pop("workplace:1:1")
    schema, _, eligible = synthesis_contract(snapshot)
    assert schema["properties"]["workplace_competencies"] == {"type": "null"}
    assert validate_synthesis(SimpleNamespace(model_dump=lambda **_: {"workplace_competencies": None}),
                              snapshot, eligible)["workplace_competencies"] is None


def test_final_strengths_and_independence_resolve_only_section_local_pairs():
    from app.services.ai.ai_service import compact_wire_schema
    from app.services.internship_final_ai import resolve_evidence_selections, synthesis_contract

    snapshot = {"role": "backend_developer", "tasks": [], "reviews": [], "sources": {
        "technical:1:1": {"scope": "technical", "summary": "Setup guide."},
        "workplace:1:1": {"scope": "workplace", "summary": "Explicitly acknowledged the request.",
                          "competencies": ["communication"]},
    }}
    schema, context, eligible = synthesis_contract(snapshot, paired_selections=True)
    selections = context["evidence_selections"]
    native = compact_wire_schema(schema, array_bounds=True)
    for section, definition in zip(selections, ("SelectionFinding1", "SelectionFinding2")):
        ids = native["$defs"][definition]["properties"]["evidence_selection_ids"]
        assert ids["maxItems"] == 5 and set(ids["items"]["enum"]) == set(selections[section])
    acknowledgement, documentation = selections["strengths"]
    independence, = selections["observable_independence"]
    assert selections["observable_independence"][independence]["ref"] == "technical:1:1"
    assert selections["strengths"][acknowledgement]["basis"] == "acknowledgement"
    finding = {"text": "The student described the setup decision in writing."}
    raw = {
        "strengths": [finding | {"evidence_selection_ids": [documentation]}],
        "observable_independence": finding | {"evidence_selection_ids": [independence]},
    }
    resolved = resolve_evidence_selections(raw, selections)
    assert resolved["observable_independence"]["basis"] == "documentation"
    assert resolved["strengths"][0]["evidence_refs"] == ["technical:1:1"]
    duplicate = raw | {"strengths": [finding | {"evidence_selection_ids": [documentation, documentation]}]}
    assert resolve_evidence_selections(duplicate, selections) == resolved
    assert "technical:1:1" in eligible["observable_independence"]
    for ids, error in (
        ([documentation, acknowledgement], "one shared basis"),
        ([independence], "listed for this section"),
        (["fabricated"], "listed for this section"),
        ([acknowledgement] * 6, "one to 5"),
    ):
        with pytest.raises(ValueError, match=error):
            resolve_evidence_selections(raw | {
                "strengths": [finding | {"evidence_selection_ids": ids}],
            }, selections)
    with pytest.raises(ValueError, match="return only text"):
        resolve_evidence_selections(raw | {
            "observable_independence": raw["observable_independence"] | {"basis": "implementation"},
        }, selections)


def test_concern_inventory_separates_history_from_current_progression():
    from app.services.internship_final_ai import concern_inventory, validate_sections

    refs = [f"learning:{sprint}:1" for sprint in range(1, 5)]
    states = ["identified", "persistent", "resolved", "identified"]
    sources = {ref: {"scope": "learning", "dimension": "critical_thinking" if index < 3 else "feedback_incorporation",
                     "state": state}
               for index, (ref, state) in enumerate(zip(refs, states))}
    snapshot = {"sources": sources}
    inventory = concern_inventory(snapshot)
    assert not inventory["persistent"]
    assert (refs[0], refs[2]) in inventory["resolved"]
    finding = {"text": "The earlier reasoning issue was resolved.", "evidence_refs": [refs[0], refs[2]],
               "scope": None, "sprints": None, "basis": "documented_progress", "state": "resolved"}
    assert validate_sections({"concerns": [finding.copy()]}, snapshot, {}, require_basis=True)["concerns"][0]["scope"] == "cross_sprint"
    for replacement in ([refs[0], refs[3]], [refs[2]], [refs[0], refs[1], refs[2]]):
        with pytest.raises(ValueError, match="unsupported_concern_progression"):
            validate_sections({"concerns": [finding | {"evidence_refs": replacement}]}, snapshot, {}, require_basis=True)
    assert validate_sections({"concerns": []}, {"sources": {}}, {}, require_basis=True) == {"concerns": []}


def test_partial_and_unanswered_defence_are_not_synthesis_evidence():
    from app.services.internship_final_ai import synthesis_contract

    sources = {
        "defence:1:1": {"scope": "technical", "summary": "Specific explanation."},
        "defence:1:2": {"scope": "technical", "summary": "Partial explanation."},
        "satisfaction:1": {"scope": "satisfaction", "summary": ["No observation available."]},
    }
    reviews = [{
        "sprint": 1, "assessment": {"satisfaction": {"category": "Neutral", "timing_available": False}},
        "defence": [{"ref": f"defence:1:{i}", "answer": "Response" if i < 3 else "",
                     "evaluation": {"status": status}}
                    for i, status in enumerate(("demonstrated", "partial", "unanswered"), 1)],
    }]
    _, context, eligible = synthesis_contract({
        "role": "backend_developer", "tasks": [], "sources": sources, "reviews": reviews,
    })
    assert eligible["understanding"] == ["defence:1:1"]
    assert eligible["observable_independence"] == ["defence:1:1"]
    assert set(context["defence_samples"]) == {"defence:1:1"}
    assert all("defence:1:2" not in refs and "satisfaction:1" not in refs for refs in eligible.values())


def test_cross_sprint_learning_progress_needs_a_shared_topic():
    from app.services.internship_final_ai import validate_sections

    sources = {
        "learning:1:1": {"scope": "learning", "dimension": "critical_thinking", "state": "resolved"},
        "learning:3:1": {"scope": "learning", "dimension": "technical_independence", "state": "resolved"},
    }
    finding = {"text": "The reasoning improved from Sprint 1 to Sprint 3.", "evidence_refs": list(sources),
               "scope": None, "sprints": None, "basis": "documented_progress"}
    with pytest.raises(ValueError, match="unsupported_learning_progression"):
        validate_sections({"learning": finding.copy()}, {"sources": sources}, {}, require_basis=True)
    sources["learning:3:1"]["dimension"] = "critical_thinking"
    with pytest.raises(ValueError, match="unsupported_learning_progression"):
        validate_sections({"learning": finding.copy()}, {"sources": sources}, {}, require_basis=True)
    sources["learning:1:1"]["state"] = "identified"
    assert validate_sections({"learning": finding}, {"sources": sources}, {},
                             require_basis=True)["learning"]["sprints"] == [1, 3]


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
