"""Offline contract replay. Original provider telemetry is never rewritten."""

import hashlib
import json
from pathlib import Path

import pytest

from app.services.internship_behavioural_facts import (
    CONTRACT, INDICATORS, BehaviouralJudgment, SatisfactionFacts, band_issues, canonical_fact,
    canonicalize_judgment, canonicalize_band_judgment, eligible_score_bands, inventory, render_fact, render_satisfaction, score_band,
)
from app.services.internship_defence_competencies import collect_judgments, competency_jobs, judgment_schema
from app.services.internship_workplace_behaviour import coverage_count


ROOT = Path(__file__).resolve().parents[2]


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def jobs_from_fixture():
    fixture = read("phase5b_pilot_fixture.json")
    jobs = competency_jobs(fixture["references"])
    for job in jobs.values():
        job["fact_contract"] = CONTRACT
        job["behavioural_evidence"] = {ref: fixture["context"]["evidence"][ref]["behaviour"] for ref in job["evidence_refs"]}
    return fixture, jobs


def project_for_replay(job, proposal):
    """Explicit offline test projection, not a model response or persisted grade."""
    facts = inventory(job["behavioural_evidence"])
    ids = [key for key, item in facts.items() if item["source_ref"] in proposal["evidence_refs"]]
    indicator = INDICATORS[job["competency"]][2 if job["competency"] == "professional_judgment" else 0]
    return {"score": proposal["score"], "band": score_band(proposal["score"]), "fact_ids": ids,
            "indicators": [{"fact_id": key, "indicator": indicator} for key in ids]}


@pytest.mark.parametrize("filename,expected_hash,expected_rounds", [
    ("phase5b_live_pilot_result.json", "354663fd04d3090c2fa154e7ef960f019e410ba0cd42305a8796f2fe67b4d8cc", [{"j2", "j3"}]),
    ("phase5b_live_reverification_result.json", "1401ca2611119997915701dbc7a291a7f85d3cd517877796d0ec03f448fe21fe", [set(), {"j2", "j3"}]),
])
def test_saved_live_responses_replay_without_accepting_unrestricted_prose(filename, expected_hash, expected_rounds):
    assert hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() == expected_hash
    fixture, jobs = jobs_from_fixture()
    retained = {}
    for round_record, accepted_ids in zip(read(filename)["validation_rounds"], expected_rounds, strict=True):
        proposals = round_record["proposals"]
        pending = {key: jobs[key] for key in proposals}
        accepted, issues = collect_judgments(pending, proposals, set(fixture["context"]["evidence"]))
        assert not accepted and set(issues) == set(proposals)
        assert all(value == ["invalid_structured_behavioural_judgment"] for value in issues.values())
        projected = {key: project_for_replay(jobs[key], proposal) for key, proposal in proposals.items()}
        accepted, issues = collect_judgments(pending, projected, set(fixture["context"]["evidence"]))
        assert set(accepted) == accepted_ids
        for key in {"j1", "j4"} & set(proposals):
            assert "material_rejected_judgment_requires_weak_or_minimal" in issues[key]
        for key, row in accepted.items():
            assert row["score"] == proposals[key]["score"]
            assert row["justification"] != proposals[key]["justification"]
            assert not any("test execution was unknown" in gap.lower() or "provided actionable handoff notes" in gap.lower() for gap in row["gaps"])
            assert coverage_count(list(jobs[key]["behavioural_evidence"].values())) == 1
        retained.update(accepted)
    assert set(retained) == {"j2", "j3"}
    assert hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() == expected_hash


def test_fact_identity_stable_across_scope_and_distinct_revisions():
    _, jobs = jobs_from_fixture()
    judgment = jobs["j1"]["behavioural_evidence"]["workplace:1"]
    assert canonical_fact("workplace:1", judgment)["id"] == canonical_fact("s4:workplace:1", judgment)["id"]
    facts = list(inventory(jobs["j3"]["behavioural_evidence"]).values())
    assert len({fact["id"] for fact in facts}) == 2
    assert len({fact["opportunity_id"] for fact in facts}) == 1
    assert facts[-1]["kind"] == "observed_communication"
    assert facts[-1]["test_execution"] == "unknown"
    assert facts[-1]["excerpt"] in render_fact(facts[-1])
    assert "Student passage:" in render_fact(facts[-1])


@pytest.mark.parametrize("text", ["The test suite was never run.", "The verification was left unfinished.",
                                  "Schema retention was successfully finalized.", "The handoff documentation was delivered.",
                                  "Errors in ownership caused an actual breach."])
def test_paraphrased_free_prose_cannot_enter_new_contract(text):
    _, jobs = jobs_from_fixture()
    job = jobs["j3"]
    facts = inventory(job["behavioural_evidence"])
    raw = {"score": 75, "band": "Proficient", "fact_ids": list(facts),
           "indicators": [{"fact_id": key, "indicator": "clear_actionable_communication"} for key in facts]}
    canonical = canonicalize_judgment(raw, job)
    assert canonical["score"] == 75
    with pytest.raises(ValueError):
        canonicalize_judgment(raw | {"justification": text}, job)
    assert text not in json.dumps(canonical)


def test_band_consistency_counterevidence_and_indicator_eligibility():
    _, jobs = jobs_from_fixture()
    job = jobs["j1"]
    facts = inventory(job["behavioural_evidence"])
    key = next(iter(facts))
    raw = {"score": 35, "band": "Weak", "fact_ids": [key], "indicators": [{"fact_id": key, "indicator": "materially_inappropriate_decision"}]}
    assert canonicalize_judgment(raw, job)["score"] == 35
    with pytest.raises(ValueError, match="inconsistent_rubric_band_and_score"):
        canonicalize_judgment(raw | {"band": "Limited"}, job)
    with pytest.raises(ValueError, match="unsupported_fact_indicator_pair"):
        canonicalize_judgment(raw | {"indicators": [{"fact_id": key, "indicator": "defensible_reasoning"}]}, job)
    with pytest.raises(ValueError, match="material_rejected_decision_requires_scored_assessment"):
        canonicalize_judgment({"score": None, "band": "Unassessed", "fact_ids": [], "indicators": []}, job)
    earlier = job["behavioural_evidence"]["workplace:1"]
    improved = earlier | {"opportunity_id": "later", "source_id": "later", "sprint": 4, "revision": 2,
                          "polarity": "positive", "impact": "none", "verdict": "ACCEPTED", "corroborated": True}
    records = {"a": earlier, "b": improved}
    assert not band_issues(65, "Developing", ["materially_inappropriate_decision", "defensible_reasoning"], records, ["a", "b"])
    assert "unaddressed_adverse_evidence" in band_issues(75, "Proficient", ["defensible_reasoning"], records, ["b"])


def test_satisfaction_renders_selected_facts_not_model_factual_text():
    _, jobs = jobs_from_fixture()
    records = jobs["j1"]["behavioural_evidence"]
    fact_id = next(iter(inventory(records)))
    value = SatisfactionFacts(category="Dissatisfied", fact_ids=[fact_id])
    result = render_satisfaction(value, records, False)
    assert result["category"] == "Dissatisfied" and result["behavioural_fact_ids"] == [fact_id]
    assert "I will disable" in result["reasons"][0] and "unverified" in result["reasons"][0]
    with pytest.raises(ValueError):
        SatisfactionFacts.model_validate({"category":"Neutral", "fact_ids": [], "reasons":["A breach occurred"]})


def test_provider_schema_distinguishes_technical_and_behavioural_records():
    schema = judgment_schema(behavioural=True, technical=True)
    assert "BehaviouralJudgment" in schema["$defs"] and "Judgment" in schema["$defs"]
    assert set(schema["$defs"]["BehaviouralJudgment"]["properties"]) == {"job_id", "band_choice", "position", "fact_ids", "indicators"}
    assert "justification" in schema["$defs"]["Judgment"]["properties"]
    assert set(judgment_schema(behavioural=True, technical=False)["$defs"]) == {"BehaviouralJudgment", "IndicatorSelection"}
    # The provider compact schema must resolve every reference from the root.
    from app.services.ai.ai_service import compact_wire_schema
    compact = compact_wire_schema(schema)
    assert compact["$defs"]["BehaviouralJudgment"]["properties"]["indicators"]["items"]["$ref"] == "#/$defs/IndicatorSelection"


@pytest.mark.parametrize("decision", ["Ignore required accessible input labels.", "Disable mandatory ownership checks.",
    "Expose private records for simpler integration.", "Skip mandatory de-identification.", "Remove required permission checks."],
    ids=["frontend", "backend", "full_stack", "data_analyst", "mobile"])
def test_material_rejected_decision_is_not_limited_across_roles(decision):
    _, jobs = jobs_from_fixture()
    record = next(iter(jobs["j1"]["behavioural_evidence"].values())) | {"excerpt": decision, "event_mode": "decision"}
    evidence = {"a": record}
    assert "material_rejected_judgment_requires_weak_or_minimal" in band_issues(45, "Limited", ["partial_reasoning"], evidence, ["a"])
    assert not band_issues(35, "Weak", ["materially_inappropriate_decision"], evidence, ["a"])
    assert [(band["band"], band["lower"], band["upper"]) for band in eligible_score_bands("professional_judgment", evidence)] == [("Weak", 20, 39)]
    assert "minimal_band_requires_severe_adverse_evidence" in band_issues(10, "Minimal", ["materially_inappropriate_decision"], evidence, ["a"])


def test_unavailable_opportunity_is_authoritative_but_never_assessable():
    from app.services.internship_behavioural_facts import unavailable_fact
    event = {"id": "event-a", "status": "skipped", "system_unavailable": True, "delivered_at": None,
             "failure_code": "provider_unavailable", "opportunity_plan": {"assigned_dimensions": ["collaboration"]}}
    fact = unavailable_fact(event)
    assert fact == unavailable_fact(event) and fact["opportunity_id"] == "event-a"
    assert not fact["assessment_eligible"] and not fact["student_obligation_opened"]
    assert fact["assigned_competencies"] == ["collaboration"]

def test_frozen_latest_proposal_and_independent_band_selection():
    _, jobs = jobs_from_fixture()
    job = jobs["j3"]
    result = read("phase5b_live_fact_contract_result.json")
    for round_record in result["validation_rounds"]:
        raw = round_record["proposals"]["j3"]
        assert raw["score"] == 85
        with pytest.raises(ValueError, match="strong_band_requires_independent_opportunities"):
            canonicalize_judgment(raw, job)
    assert hashlib.sha256((ROOT / "phase5b_live_fact_contract_result.json").read_bytes()).hexdigest() == "2101a5d821d49534f891ee152e77e9b29c797d1000f806c8b8f4e38c32efe9aa"
    records = job["behavioural_evidence"]
    bands = eligible_score_bands(job["competency"], records)
    assert [band["band"] for band in bands] == ["Developing", "Proficient"]
    selection = {"band_choice": 1, "position": 6, "fact_ids": raw["fact_ids"], "indicators": raw["indicators"]}
    assert canonicalize_band_judgment(selection, job)["score"] == 76
    with pytest.raises(ValueError, match="ineligible_band_choice"):
        canonicalize_band_judgment(selection | {"band_choice": 2}, job)
    with pytest.raises(ValueError, match="position_outside_selected_band"):
        canonicalize_band_judgment(selection | {"position": 15}, job)
    with pytest.raises(ValueError):
        canonicalize_band_judgment(raw, job)


@pytest.mark.parametrize("dimension", list(INDICATORS))
def test_scope_band_eligibility_across_competencies(dimension):
    _, jobs = jobs_from_fixture()
    record = next(iter(jobs["j3"]["behavioural_evidence"].values())) | {
        "dimension": dimension, "polarity": "positive", "basis": "demonstrated", "corroborated": True}
    names = lambda records: [item["band"] for item in eligible_score_bands(dimension, records)]
    assert names({}) == []
    assert names({"a": record}) == ["Developing", "Proficient"]
    assert names({"a": record, "b": record | {"revision": 2}}) == ["Developing", "Proficient"]
    assert names({"a": record, "b": record | {"opportunity_id": "other"}}) == ["Developing", "Proficient", "Strong", "Exceptional"]
    adverse = record | {"polarity": "negative", "impact": "severe", "verdict": "REVISION_REQUIRED"}
    assert "Minimal" in names({"a": adverse})
    assert "Weak" in names({"a": adverse})
    assert "Strong" not in names({"a": adverse, "b": record})
    assert "Proficient" in names({"a": adverse, "b": record})

def test_band_placement_null_and_single_band_boundaries():
    _, jobs = jobs_from_fixture()
    job = jobs["j1"]
    key = next(iter(inventory(job["behavioural_evidence"])))
    raw = {"band_choice": 0, "position": 0, "fact_ids": [key],
           "indicators": [{"fact_id": key, "indicator": "materially_inappropriate_decision"}]}
    assert canonicalize_band_judgment(raw, job)["score"] == 20
    assert canonicalize_band_judgment(raw | {"position": 19}, job)["score"] == 39
    with pytest.raises(ValueError, match="position_outside_selected_band"):
        canonicalize_band_judgment(raw | {"position": 20}, job)
    unassessed = {"band_choice": None, "position": None, "fact_ids": [], "indicators": []}
    with pytest.raises(ValueError, match="material_rejected_decision_requires_scored_assessment"):
        canonicalize_band_judgment(unassessed, job)
    assert canonicalize_band_judgment(unassessed, {"competency": "communication", "behavioural_evidence": {}})["score"] is None
