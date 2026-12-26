"""Backend-owned behavioural facts and finite, evidence-scoped semantic indicators."""

from hashlib import sha256
import json
from typing import Literal

from pydantic import Field, StrictInt

from app.schemas.internship_blueprint import StrictModel
from app.services.internship_workplace_behaviour import BANDS, meaningful, score_band_issues
from app.services.internship_workplace_claims import factual_context


CONTRACT = "behavioural-facts-v1"
SCORE_SELECTION_CONTRACT = "behavioural-band-placement-v1"
Band = Literal["Unassessed", "Minimal", "Weak", "Limited", "Developing", "Proficient", "Strong", "Exceptional"]

# Semantic indicators describe the quality of an observed behaviour, not an
# external fact or an event outcome. The model selects the applicable ones.
INDICATORS = {
    "adaptability": ("responsive_adjustment", "partial_adjustment", "resistance_to_change"),
    "communication": ("clear_actionable_communication", "incomplete_communication", "ineffective_communication"),
    "collaboration": ("constructive_coordination", "partial_coordination", "coordination_deficiency"),
    "professional_judgment": ("defensible_reasoning", "partial_reasoning", "materially_inappropriate_decision"),
    "time_management": ("effective_prioritization", "incomplete_follow_through", "obligation_management_deficiency"),
}
INTERPRETATIONS = {
    "responsive_adjustment": "Relevant adjustment to a changed constraint.",
    "partial_adjustment": "Adjustment has limitations in relevance, completeness or substantiation.",
    "resistance_to_change": "The recorded response indicates difficulty adapting to a required change.",
    "clear_actionable_communication": "Clear, relevant communication with an actionable next step.",
    "incomplete_communication": "Communication is relevant but lacks detail, clarity or follow-through evidence.",
    "ineffective_communication": "The recorded communication has material or repeated deficiencies.",
    "constructive_coordination": "Relevant coordination and articulation of shared responsibility.",
    "partial_coordination": "Coordination is limited in clarity, reciprocal engagement or substantiation.",
    "coordination_deficiency": "The recorded interaction indicates a coordination deficiency.",
    "defensible_reasoning": "A defensible choice with relevant reasoning or trade-offs.",
    "partial_reasoning": "Reasoning is partially defensible but limited in risk or alternatives.",
    "materially_inappropriate_decision": "The recorded decision indicates materially inappropriate judgment; actual consequences are not inferred.",
    "effective_prioritization": "Relevant prioritization and consideration of actionable obligations.",
    "incomplete_follow_through": "Planning or follow-through is incompletely substantiated.",
    "obligation_management_deficiency": "The recorded behaviour indicates deficient handling of an actionable obligation.",
}
RECOMMENDATIONS = {
    "adaptability": "Explain changed constraints, verify retained requirements and cite the actual change outcome.",
    "communication": "Clarify responsibilities, specify next actions and distinguish plans from completed work.",
    "collaboration": "Record reciprocal dependency coordination, ownership and the resulting handoff.",
    "professional_judgment": "Compare defensible alternatives against mandatory constraints and explain foreseeable risks before deciding.",
    "time_management": "Prioritize actionable obligations, communicate blockers and document verified follow-through.",
}
INDICATOR_RECOMMENDATIONS = {
    "responsive_adjustment": "Use another independent change opportunity to show adjustment and retained requirements.",
    "partial_adjustment": "Explain which changed requirement is addressed and cite the retained behaviour check.",
    "resistance_to_change": "Revisit the indicated changed requirement, identify the needed adjustment and provide its revised evidence.",
    "clear_actionable_communication": "Continue using concrete clarifications and record the next response or confirmed handoff.",
    "incomplete_communication": "Make the missing owner, request, or next action explicit in the response.",
    "ineffective_communication": "Answer the requested clarification directly and identify responsibility and the next action.",
    "constructive_coordination": "Continue documenting separate reciprocal handoffs and ownership decisions.",
    "partial_coordination": "Request a specific dependency confirmation and record the counterpart response.",
    "coordination_deficiency": "Resolve the outstanding handoff by identifying the shared dependency and agreed responsibility.",
    "defensible_reasoning": "Explain relevant trade-offs and limitations in another independent decision.",
    "partial_reasoning": "Compare a credible alternative and explain the constraint, risk and mitigation before deciding.",
    "materially_inappropriate_decision": "Before proposing a workaround, identify mandatory constraints and compare alternatives that preserve them.",
    "effective_prioritization": "Record another independent prioritization decision and its actionable follow-through.",
    "incomplete_follow_through": "Link the proposed sequence to an observable next action or verified obligation outcome.",
    "obligation_management_deficiency": "Identify the actionable outstanding obligation, prioritize it and communicate any blocker.",
}


class IndicatorSelection(StrictModel):
    fact_id: str
    indicator: str


class BehaviouralJudgment(StrictModel):
    score: StrictInt | None = Field(ge=0, le=100)
    band: Band
    fact_ids: list[str] = Field(max_length=16)
    indicators: list[IndicatorSelection] = Field(max_length=16)


class BandPlacementJudgment(StrictModel):
    band_choice: StrictInt | None = Field(ge=0, le=6)
    position: StrictInt | None = Field(ge=0, le=100)
    fact_ids: list[str] = Field(max_length=16)
    indicators: list[IndicatorSelection] = Field(max_length=16)


class SatisfactionFacts(StrictModel):
    category: Literal["Satisfied", "Neutral", "Dissatisfied"]
    fact_ids: list[str] = Field(max_length=5)


def score_band(score):
    return "Unassessed" if score is None else next(label for floor, label in BANDS if score >= floor)


def canonical_fact(ref, record):
    """Stable source identity independent of sprint/cumulative citation prefixes."""
    origin = [record.get(key) for key in ("opportunity_id", "source_id", "revision", "dimension", "evidence_id", "excerpt")]
    key = "bf:" + sha256(json.dumps(origin, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()[:24]
    facts = factual_context(record)
    basis = facts["recorded_basis"]
    kind = ("receipt" if basis == "acknowledgement" else "stated_intention" if basis == "intent" else
            "reported_action" if basis == "reported" else
            "demonstrated_implementation" if basis == "demonstrated" and facts["recorded_outcome"] == "accepted_static_change" else
            "observed_communication" if basis == "demonstrated" and record.get("dimension") in {"communication", "collaboration"} else
            "observed_decision" if basis == "demonstrated" and record.get("dimension") == "professional_judgment" else
            "observed_response" if basis == "demonstrated" else "unknown")
    return {"id": key, "source_ref": ref, "source_id": record.get("source_id"), "revision": record.get("revision"),
            "passage_id": record.get("evidence_id"), "opportunity_id": record["opportunity_id"],
            "competency": record["dimension"], "sprint": record.get("sprint"), "kind": kind,
            "basis": basis, "excerpt": record.get("excerpt"), "assessment_eligible": meaningful(record),
            "required_action": record.get("required_action"),
            "recorded_polarity": record.get("polarity"), "recorded_impact": record.get("impact"),
            "recorded_review": facts["recorded_outcome"], "corroborated": facts["corroborated"],
            "stated_intentions": facts["stated_intentions"], "test_execution": "unknown", "security_incident": "unknown",
            "system_interruption": bool(facts["timing"].get("provider_interrupted")), "timing": facts["timing"]}


def inventory(records):
    return {fact["id"]: fact for ref, record in records.items() for fact in [canonical_fact(ref, record)]}


def unavailable_fact(event):
    """An authoritative undelivered/system-unavailable opportunity is never score evidence."""
    assert event.get("system_unavailable") and not event.get("delivered_at")
    identity = str(event["id"])
    key = "bf:" + sha256((identity + ":system-unavailable").encode()).hexdigest()[:24]
    return {"id": key, "source_ref": identity, "opportunity_id": identity, "kind": "system_unavailable",
            "basis": "authoritative_event_status", "assessment_eligible": False,
            "assigned_competencies": (event.get("opportunity_plan") or {}).get("assigned_dimensions", []),
            "recorded_status": event["status"], "reason": event.get("failure_code"), "student_obligation_opened": False}


def render_fact(fact, limit=260):
    """Quote a bounded original passage, never paraphrase its factual assertions."""
    excerpt = fact.get("excerpt") or ""
    passage = f' Student passage: “{excerpt[:limit]}{"…" if len(excerpt) > limit else ""}”.' if excerpt else " Student passage unavailable."
    outcome = fact["recorded_review"].replace("_", " ")
    return (f"{fact['id']} ({fact['source_ref']}) — {fact['kind'].replace('_', ' ')}; recorded review: {outcome}."
            + passage + " Test execution and actual security incident status are unverified.")


def render_fact_summary(facts):
    return "Recorded workplace facts: " + "; ".join(
        f"{fact['source_ref']} ({fact['kind'].replace('_', ' ')}; {fact['recorded_review'].replace('_', ' ')})"
        for fact in facts
    ) + ". Original passages appear in the evidence appendix. Test execution and actual incidents are unverified."


def permitted_indicators(dimension, records):
    positive, partial, adverse = INDICATORS[dimension]
    flags = {item.get("polarity") for item in records if meaningful(item)}
    return ([positive] if flags & {"positive", "mixed"} else []) + ([partial] if flags else []) + ([adverse] if flags & {"negative", "mixed"} else [])


def decisive_material_rejection(records):
    meaningful_records = [item for item in records if meaningful(item)]
    return (any(item.get("dimension") == "professional_judgment" and item.get("basis") == "demonstrated"
                and item.get("polarity") == "negative" and item.get("impact") in {"material", "severe"}
                and item.get("verdict") == "REVISION_REQUIRED" and item.get("event_mode") in {None, "decision"}
                and item.get("excerpt") for item in meaningful_records)
            and not any(item.get("polarity") in {"positive", "mixed"} for item in meaningful_records))


def band_issues(score, band, indicators, records, refs):
    issues = score_band_issues(score, refs, records)
    if score_band(score) != band:
        issues.append("inconsistent_rubric_band_and_score")
    if score is None:
        return issues
    selected = [records[ref] for ref in refs]
    dimension = selected[0]["dimension"] if selected else None
    if not dimension:
        return issues
    positive, partial, adverse = INDICATORS[dimension]
    if not indicators or len(set(indicators)) != len(indicators) or not set(indicators) <= set(permitted_indicators(dimension, selected)):
        issues.append("unsupported_rubric_indicator")
    if score >= 70 and positive not in indicators:
        issues.append("proficient_band_requires_positive_indicator")
    if score < 40 and adverse not in indicators:
        issues.append("weak_or_minimal_band_requires_adverse_indicator")
    if score < 60 and not ({partial, adverse} & set(indicators)):
        issues.append("low_band_requires_limitation_indicator")
    # A material rejected, wholly adverse professional decision with no effective
    # counterevidence cannot be classified as merely partially defensible. A later
    # positive/mixed record is considered holistically by the existing gates.
    if dimension == "professional_judgment":
        if decisive_material_rejection(records.values()) and score >= 40:
            issues.append("material_rejected_judgment_requires_weak_or_minimal")
    return sorted(set(issues))


def eligible_score_bands(dimension, records):
    """Scope-wide eligibility; selected evidence must still pass every gate."""
    refs = [ref for ref, record in records.items() if meaningful(record)]
    indicators = permitted_indicators(dimension, [records[ref] for ref in refs])
    bands = []
    upper = 100
    for lower, band in BANDS:
        if not band_issues(lower, band, indicators, records, refs):
            bands.append({"band": band, "lower": lower, "upper": upper, "position_max": upper - lower})
        upper = lower - 1
    return [{"choice": choice, **band} for choice, band in enumerate(reversed(bands))]


def canonicalize_band_judgment(raw, job):
    value = BandPlacementJudgment.model_validate(raw)
    bands = eligible_score_bands(job["competency"], job["behavioural_evidence"])
    common = {"fact_ids": value.fact_ids, "indicators": [item.model_dump() for item in value.indicators]}
    if value.band_choice is None and value.position is None:
        return canonicalize_judgment({**common, "score": None, "band": "Unassessed"}, job)
    if value.band_choice is None or value.band_choice >= len(bands):
        raise ValueError("ineligible_band_choice")
    band = bands[value.band_choice]
    if value.position is None or value.position > band["position_max"]:
        raise ValueError("position_outside_selected_band")
    result = canonicalize_judgment({**common, "score": band["lower"] + value.position, "band": band["band"]}, job)
    result["behavioural_judgment"]["score_selection"] = {
        "contract": SCORE_SELECTION_CONTRACT, "band_choice": value.band_choice, "position": value.position,
        "lower": band["lower"], "upper": band["upper"],
    }
    return result


def canonicalize_judgment(raw, job):
    """Only selected facts and semantic indicators reach the rendered record."""
    value = BehaviouralJudgment.model_validate(raw)
    records = job["behavioural_evidence"]
    facts = inventory(records)
    if len(set(value.fact_ids)) != len(value.fact_ids) or not set(value.fact_ids) <= set(facts):
        raise ValueError("invalid_or_out_of_scope_behavioural_fact")
    if value.score is None:
        if value.fact_ids or value.indicators or value.band != "Unassessed":
            raise ValueError("invalid_unassessed_behavioural_judgment")
        if decisive_material_rejection(records.values()):
            raise ValueError("material_rejected_decision_requires_scored_assessment")
        return {"id": job["competency"], "strength": "Insufficient", "score": None,
                "justification": "Eligible workplace evidence did not support a proficiency judgment.",
                "strengths": [], "gaps": [], "recommendations": [], "evidence_refs": []}
    selected = [facts[key] for key in value.fact_ids]
    refs = [item["source_ref"] for item in selected]
    pairs = [(item.fact_id, item.indicator) for item in value.indicators]
    if len(set(pairs)) != len(pairs) or {key for key, _ in pairs} != set(value.fact_ids) or any(
        indicator not in permitted_indicators(job["competency"], [records[facts[key]["source_ref"]]])
        for key, indicator in pairs
    ):
        raise ValueError("unsupported_fact_indicator_pair")
    codes = list(dict.fromkeys(indicator for _, indicator in pairs))
    if issues := band_issues(value.score, value.band, codes, records, refs):
        raise ValueError(",".join(issues))
    dimension = job["competency"]
    positive, partial, adverse = INDICATORS[dimension]
    return {"id": dimension, "strength": "Extensive" if value.score >= 80 else "Adequate" if value.score >= 60 else "Limited",
            "score": value.score, "justification": f"{value.band} — " + " ".join(INTERPRETATIONS[key] for key in codes),
            "strengths": [INTERPRETATIONS[positive]] if positive in codes else [],
            "gaps": [INTERPRETATIONS[key] for key in codes if key in {partial, adverse}],
            "recommendations": [INDICATOR_RECOMMENDATIONS[key] for key in codes], "evidence_refs": refs,
            "behavioural_judgment": {"contract": CONTRACT, "band": value.band, "fact_ids": value.fact_ids,
                                     "indicators": [item.model_dump(mode="json") for item in value.indicators], "facts": selected}}


def render_satisfaction(value, records, timing_available):
    from app.services.internship_workplace_behaviour import validate_satisfaction
    from app.services.internship_defence_ai import Satisfaction

    facts = inventory(records)
    if len(set(value.fact_ids)) != len(value.fact_ids) or not set(value.fact_ids) <= set(facts):
        raise ValueError("invalid_satisfaction_fact_id")
    selected = [facts[key] for key in value.fact_ids]
    refs = [item["source_ref"] for item in selected]
    result = Satisfaction(category=value.category, reasons=["Categorical judgment based on selected recorded conduct."],
                          strengths=[], expectations=[], timing_available=timing_available, evidence_refs=refs)
    canonical = validate_satisfaction(result, records)
    if selected:
        canonical["reasons"] = [render_fact(item) for item in selected]
        canonical["expectations"] = list(dict.fromkeys(RECOMMENDATIONS[item["competency"]] for item in selected
                                                       if item["recorded_polarity"] in {"negative", "mixed"}))
    canonical["behavioural_fact_ids"] = value.fact_ids
    return canonical
