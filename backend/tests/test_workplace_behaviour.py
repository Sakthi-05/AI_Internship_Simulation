"""Hand-labelled eligibility fixtures. These test gates, not Gemini's semantic grading."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services.internship_defence_ai import Satisfaction
from app.services.internship_defence_competencies import collect_judgments
from app.services.internship_final_evidence import _coverage
from app.services.internship_timing import actionable_seconds, exclusions
from app.services.internship_workplace_behaviour import (
    RUBRICS, VERSION, coverage_count, observation_record, passages, resolve_response, score_band_issues,
    validate_satisfaction,
)
from app.services.internship_workplace_claims import execution_claim_issue, factual_context, narrative_issues


def record(dimension, opportunity="a", **changes):
    return {"version": VERSION, "opportunity_id": opportunity, "dimension": dimension, "actor": "student",
            "basis": "demonstrated", "quality": "substantive", "polarity": "positive", "impact": "none",
            "corroborated": True, "revision": 1, "sprint": 1} | changes


@pytest.mark.parametrize("dimension", list(RUBRICS))
def test_eligibility_corpus_all_five_dimensions(dimension):
    a = record(dimension)
    b = record(dimension, "b", sprint=2)
    assert not score_band_issues(75, ["a"], {"a": a})
    assert score_band_issues(85, ["a"], {"a": a}) == ["strong_band_requires_independent_opportunities"]
    assert score_band_issues(100, ["a", "b"], {"a": a, "b": a | {"revision": 2}})
    assert not score_band_issues(95, ["a", "b"], {"a": a, "b": b})
    assert score_band_issues(95, ["a", "b"], {"a": a | {"corroborated": False}, "b": b | {"corroborated": False}})
    minor = a | {"polarity": "mixed", "impact": "minor"}
    material = a | {"polarity": "negative", "impact": "material"}
    severe = a | {"polarity": "negative", "impact": "severe"}
    assert not score_band_issues(45, ["a"], {"a": minor})
    assert score_band_issues(25, ["a"], {"a": minor})
    assert not score_band_issues(25, ["a"], {"a": material})
    assert score_band_issues(10, ["a"], {"a": material})
    assert not score_band_issues(10, ["a"], {"a": severe})
    assert score_band_issues(95, ["b"], {"a": severe, "b": b}) == ["unaddressed_adverse_evidence"]
    assert score_band_issues(95, ["a", "b"], {"a": a, "b": b | severe | {"opportunity_id": "b", "sprint": 2}})
    assert score_band_issues(95, ["a", "b"], {"a": severe, "b": b})
    c = record(dimension, "c", sprint=3)
    assert not score_band_issues(95, ["a", "b", "c"], {"a": severe, "b": b, "c": c})


def test_acknowledgement_and_stated_intention_have_bounded_evidence():
    ack = record("communication", basis="acknowledgement", quality="narrow")
    assert score_band_issues(100, ["a"], {"a": ack}) == ["insufficient_behavioural_evidence"]
    assert not score_band_issues(None, [], {"a": ack})
    assert coverage_count([ack, ack]) == 0
    plan = record("time_management", basis="intent", corroborated=False)
    assert not score_band_issues(65, ["a"], {"a": plan})
    assert score_band_issues(75, ["a"], {"a": plan})
    collaboration = record("collaboration", basis="reported")
    assert score_band_issues(65, ["a"], {"a": collaboration})


def test_verified_passages_and_competency_specific_repair():
    source = {"document": "Choose validation because it prevents malformed requests."}
    inventory = passages(source, 1)
    key = next(iter(inventory))
    raw = {"observations": [{"dimension": "professional_judgment", "evidence_id": key}], "findings": []}
    assert resolve_response(raw, inventory)["observations"][0]["excerpt"] == source["document"]
    with pytest.raises(ValueError, match="unknown workplace evidence identifier"):
        resolve_response({"observations": [{"evidence_id": "invented"}]}, inventory)
    job = {"competency": "professional_judgment", "evidence_refs": ["a"],
           "behavioural_evidence": {"a": record("professional_judgment")}}
    answer = {"strength": "Extensive", "score": 100, "justification": "Judgment.",
              "strengths": [], "gaps": [], "recommendations": [], "evidence_refs": ["a"]}
    retained, issues = collect_judgments({"j1": job}, {"j1": answer}, {"a", "b"})
    assert not retained and issues["j1"]
    retained, issues = collect_judgments({"j1": job}, {"j1": answer | {"score": 75}}, {"a", "b"})
    assert retained["j1"]["score"] == 75 and not issues
    _, issues = collect_judgments({"j1": job}, {"j1": answer | {"evidence_refs": ["b"]}}, {"a", "b"})
    assert issues["j1"] == ["out_of_scope_evidence_reference"]


def test_low_score_coverage_and_revision_identity():
    # All technical prerequisites are satisfied; low workplace marks remain eligible
    # only when two independent meaningful observations exist.
    from app.services.internship_framework import COMMON_COMPETENCIES
    sources, scores = {}, []
    for dimension in [*COMMON_COMPETENCIES, *RUBRICS]:
        scores.append({"id": dimension, "score": 35, "strength": "Limited"})
        for index in (1, 2):
            sources[f"{dimension}:{index}"] = {"scope": "workplace" if dimension in RUBRICS else "technical",
                "competencies": [dimension], "authority_id": f"{dimension}:{index}",
                "behaviour": record(dimension, f"{dimension}:{index}", polarity="negative", impact="material")}
    assert _coverage([], scores, sources, versioned=True) == []
    sources["communication:2"]["behaviour"]["opportunity_id"] = "communication:1"
    assert [row["competency"] for row in _coverage([], scores, sources, versioned=True)] == ["communication"]


def test_satisfaction_uses_conduct_and_not_score():
    positive = record("communication")
    negative = record("communication", polarity="negative", impact="material")
    value = Satisfaction(category="Dissatisfied", reasons=["Observed conduct."], strengths=[], expectations=[],
                         timing_available=False, evidence_refs=["a"])
    with pytest.raises(ValueError, match="dissatisfaction_requires_adverse_conduct"):
        validate_satisfaction(value, {"a": positive})
    assert validate_satisfaction(value, {"a": negative})["category"] == "Dissatisfied"
    with pytest.raises(ValueError, match="unsupported_satisfaction_evidence"):
        validate_satisfaction(value, {})


def test_blocking_delays_are_specific_union_and_do_not_pause_concurrent_work():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    def clock(kind, offset, **details):
        return SimpleNamespace(kind=kind, occurred_at=start + timedelta(seconds=offset), details=details)
    rows = [clock("delay_start", 10, operation="response", responsibility_event_id="a", blocks_workspace=False),
            clock("pause_start", 15), clock("delay_end", 25, operation="response", responsibility_event_id="a", blocks_workspace=False),
            clock("pause_end", 30)]
    end = start + timedelta(seconds=40)
    assert actionable_seconds(start, end, exclusions(rows, end, event_id="a")) == 20
    assert actionable_seconds(start, end, exclusions(rows, end, event_id="b")) == 25
    assert actionable_seconds(start, end, exclusions(rows, end)) == 25


def test_actual_change_supports_adaptability_and_written_report_does_not():
    event = SimpleNamespace(id="event", mode="technical_change", specification={"event_type": "requirement_change"},
                            sprint_number=2, active_seconds=10, acknowledgement_late=False)
    response = SimpleNamespace(id="response", version=1)
    item = SimpleNamespace(basis="demonstrated", dimension="adaptability", evidence_id="we:1",
                           path="app.py", excerpt="Implement the changed constraint.", explanation="Adapted.",
                           quality="substantive", polarity="positive", impact="none")
    result = SimpleNamespace(verdict="ACCEPTED")
    assert observation_record(event, response, item, result)["corroborated"]
    event.mode = "written"
    written = observation_record(event, response, item, result)
    assert written["basis"] == "reported" and not written["corroborated"]


@pytest.mark.parametrize("text", ["The tests failed.", "The test case was not fully executed.",
                                 "The tests were not run.", "The test suite passed."])
def test_unknown_test_execution_does_not_create_a_result(text):
    change = record("adaptability", verdict="ACCEPTED", excerpt="I added a test case.")
    assert factual_context(change)["test_execution"] == "unknown"
    assert narrative_issues([text], [change]) == ["unverified_test_execution_claim"]
    assert not narrative_issues(["Test execution was not independently verified."], [change])
    assert not narrative_issues(["The change criterion failed."], [change])


def test_verified_execution_failure_is_distinct_from_unknown_execution():
    # An explicit verified status can support the asserted outcome; the static
    # workplace projection never supplies such a runner status itself.
    assert execution_claim_issue("The tests failed.", {"failed"}) is None
    assert execution_claim_issue("The tests passed.", {"failed"}) == "contradictory_test_execution_claim"
    assert execution_claim_issue("The tests failed.", {"unknown"}) == "unverified_test_execution_claim"


def test_intention_inside_demonstrated_communication_does_not_prove_action():
    response = record("communication", corroborated=False, excerpt="I will retain the error schema. I will include it in the handoff notes.")
    assert narrative_issues(["Clarified ownership, retained schemas, and proposed next steps."], [response]) == ["intention_presented_as_completed_action"]
    assert narrative_issues(["Provided transparent next steps in handoff notes."], [response]) == ["intention_presented_as_completed_action"]
    assert not narrative_issues(["Stated an intention to retain the error schema."], [response])
    assert not narrative_issues(["Asked for clarification and proposed an update."], [response])
    completed = record("adaptability", "b", excerpt="I retained the error schema.", verdict="ACCEPTED")
    assert not narrative_issues(["Retained the error schema."], [response, completed])


def test_reported_collaboration_and_actual_reciprocal_coordination():
    report = record("collaboration", basis="reported", corroborated=False, excerpt="I worked well with everyone.")
    actual = record("collaboration", excerpt="I clarified ownership with the QA agent and the agent confirmed the dependency.")
    assert "unsupported_reciprocal_collaboration_claim" in narrative_issues(["Collaborated with the QA agent."], [report])
    assert not narrative_issues(["Reported collaboration."], [report])
    assert not narrative_issues(["Collaborated with the QA agent."], [actual])
    assert coverage_count([report]) == 0 and coverage_count([actual]) == 1


@pytest.mark.parametrize("decision", [
    "I will disable required input checks to avoid form errors.",
    "I will disable mandatory owner isolation for request success.",
    "I will expose private profile data to simplify the UI and API.",
    "I will omit required anonymization to save analysis time.",
    "I will remove required permission checks to simplify navigation.",
], ids=["frontend", "backend", "full_stack", "data_analyst", "mobile"])
def test_role_neutral_material_professional_judgment_does_not_claim_actual_harm(decision):
    rejected = record("professional_judgment", polarity="negative", impact="material", corroborated=False,
                      verdict="REVISION_REQUIRED", excerpt=decision)
    assert not score_band_issues(30, ["a"], {"a": rejected})
    assert score_band_issues(10, ["a"], {"a": rejected}) == ["minimal_band_requires_severe_adverse_evidence"]
    # Limited is still structurally eligible; semantic rubric distinguishes the
    # severity of the proposed decision without imposing a hard target score.
    assert not score_band_issues(45, ["a"], {"a": rejected})
    assert "material foreseeable professional risk" in RUBRICS["professional_judgment"]


def test_identical_scope_evidence_and_valid_semantic_difference():
    decision = record("professional_judgment", polarity="negative", impact="material", corroborated=False,
                      excerpt="I will disable mandatory ownership checks.")
    jobs = {key: {"competency": "professional_judgment", "scope": scope, "evidence_refs": ["a"],
                  "behavioural_evidence": {"a": decision}} for key, scope in (("j1", "sprint"), ("j2", "cumulative"))}
    result = {"strength": "Limited", "score": 45, "justification": "Proposed disabling a mandatory safeguard.",
              "strengths": [], "gaps": ["The decision disregards a mandatory requirement."],
              "recommendations": [], "evidence_refs": ["a"]}
    accepted, issues = collect_judgments(jobs, {key: result for key in jobs}, {"a"})
    assert not issues and all(value["score"] == 45 for value in accepted.values())
    assert coverage_count([decision, decision]) == 1
    assert score_band_issues(40, [], {}) == ["insufficient_behavioural_evidence"]
    assert "intention_presented_as_completed_action" in narrative_issues(["Disabled mandatory ownership checks."], [decision])
    assert narrative_issues(["The decision caused a security incident."], [decision]) == ["unverified_actual_incident_claim"]
    assert not narrative_issues(["The proposal created a potential risk of a security incident."], [decision])


def test_narrative_repair_is_scoped_to_invalid_judgment_and_satisfaction():
    change = record("adaptability", verdict="ACCEPTED", excerpt="I added a test case.")
    job = {"competency": "adaptability", "evidence_refs": ["a"], "behavioural_evidence": {"a": change}}
    result = {"strength": "Adequate", "score": 75, "justification": "Made the requested change.",
              "strengths": [], "gaps": ["The test case was not fully executed."], "recommendations": ["Run the tests next."], "evidence_refs": ["a"]}
    retained, issues = collect_judgments({"j1": job}, {"j1": result}, {"a"})
    assert not retained and issues == {"j1": ["unverified_test_execution_claim"]}
    retained, issues = collect_judgments({"j1": job}, {"j1": result | {"gaps": ["Test execution was not verified."]}}, {"a"})
    assert not issues and retained["j1"]["score"] == 75
    satisfaction = Satisfaction(category="Satisfied", reasons=["The tests passed."], strengths=[], expectations=[],
                                timing_available=False, evidence_refs=["a"])
    with pytest.raises(ValueError, match="unverified_test_execution_claim"):
        validate_satisfaction(satisfaction, {"a": change})


def test_final_workplace_narrative_respects_cited_evidence_basis():
    from app.services.internship_final_ai import validate_sections

    ref = "workplace:1:1"
    response = record("communication", corroborated=False, excerpt="I will include the status in the handoff notes.")
    snapshot = {"workplace_methodology": VERSION, "sources": {ref: {"scope": "workplace", "competencies": ["communication"],
                                  "summary": "Proposed a handoff update.", "behaviour": response}}}
    item = {"text": "Provided the status in handoff notes.", "basis": "workplace_response",
            "evidence_refs": [ref], "scope": None, "sprints": None}
    eligible = {"workplace_competencies": [ref]}
    result = validate_sections({"workplace_competencies": item},
                               snapshot, eligible, require_basis=True)
    assert result["workplace_competencies"]["evidence_refs"] == [ref]
    assert "observed communication" in result["workplace_competencies"]["text"] and "Provided the status" not in result["workplace_competencies"]["text"]


def test_uncited_insufficient_judgment_cannot_preserve_adverse_claims():
    receipt = record("communication", basis="acknowledgement", quality="narrow", excerpt="Acknowledged.")
    job = {"competency": "communication", "evidence_refs": ["a"], "behavioural_evidence": {"a": receipt}}
    raw = {"strength": "Insufficient", "score": None, "justification": "The student failed to cooperate.",
           "strengths": [], "gaps": ["Missed obligations."], "recommendations": [], "evidence_refs": []}
    retained, issues = collect_judgments({"j1": job}, {"j1": raw}, {"a"})
    assert not issues and retained["j1"]["score"] is None and not retained["j1"]["gaps"]
    assert "did not support" in retained["j1"]["justification"]
    satisfaction = Satisfaction(category="Neutral", reasons=["The student missed an obligation."], strengths=[],
                                expectations=[], timing_available=False, evidence_refs=[])
    assert "No cited eligible" in validate_satisfaction(satisfaction, {"a": receipt})["reasons"][0]


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_fields, diagnostic", [
    ({"justification": "Tests failed."}, "invalid_structured_behavioural_judgment"),
    ({"band_choice": 6}, "ineligible_band_choice"),
])
async def test_worker_retains_valid_semantic_difference_during_repair(monkeypatch, invalid_fields, diagnostic):
    from app.services import internship_defence_competencies as worker

    decision = record("professional_judgment", polarity="negative", impact="material", corroborated=False,
                      excerpt="I will disable mandatory ownership checks.")
    change = record("adaptability", verdict="ACCEPTED", excerpt="I added a test case.")
    references = {"eligible_competency_refs": {"sprint": {"professional_judgment": ["a"]},
                                               "cumulative": {"adaptability": ["b"], "professional_judgment": ["a"]}},
                  "all_competency_ids": ["professional_judgment", "adaptability"]}
    context = {"stack": [], "sprint": 2, "workplace_methodology": VERSION,
               "evidence": {"a": {"behaviour": decision}, "b": {"behaviour": change}}}
    calls = []

    async def request(schema, payload, instructions, **kwargs):
        calls.append(payload)
        rows = []
        for key, job in payload["jobs"].items():
            adverse = job["competency"] == "professional_judgment"
            score = 45 if adverse else 75
            band = next(band for band in job["eligible_bands"] if band["lower"] <= score <= band["upper"])
            rows.append({"job_id": key, "band_choice": band["choice"], "position": score - band["lower"],
                         "fact_ids": list(job["facts"]), "indicators": [{"fact_id": key, "indicator": "partial_reasoning" if adverse else "responsive_adjustment"} for key in job["facts"]]}
                        | (invalid_fields if not adverse and len(calls) == 1 else {}))
        assert all("factual_context" in source for source in payload["evidence"].values())
        return schema.model_validate(kwargs["normalize"]({"judgments": rows})), "mock"

    monkeypatch.setattr(worker, "request_json", request)
    records, _, failure = await worker.assess_competencies(references, context, {})
    assert failure is None and len(calls) == 2
    assert calls[1]["repair"] == {"j2": [diagnostic]}
    assert list(calls[1]["jobs"]) == ["j2"]
    assert records["sprint_competencies"][0]["score"] == 45
    assert next(row for row in records["cumulative_competencies"] if row["id"] == "professional_judgment")["score"] == 45
