"""Prospective workplace evidence eligibility and canonical source selection."""

from hashlib import sha256

from sqlalchemy import select

from app.models import WorkplaceEvent


VERSION = "workplace-behaviour-v1"
RUBRICS = {
    "adaptability": "Respond to an actual changed constraint, justify the adjustment, follow through and verify retained obligations. A stated plan is not an implemented change.",
    "communication": "Provide an accurate, clear, relevant message, clarification, actionable next step or handoff. Correct acknowledgement proves receipt only and is not a deficiency.",
    "collaboration": "Coordinate an actual dependency, shared ownership or reciprocal handoff. Technical quality and claims of teamwork alone do not demonstrate collaboration.",
    "professional_judgment": (
        "Compare credible alternatives, identify risks, justify a defensible decision and show professional responsibility. "
        "Limited (40–59) describes partial defensible reasoning with omissions or limited risk consideration. Weak (20–39) "
        "is appropriate when the decision disregards a known mandatory constraint or proposes a fundamentally inappropriate "
        "choice with material foreseeable professional risk and lacks a defensible trade-off. The decision itself is evidence "
        "even if it was rejected before implementation; actual harm is not required for a Weak judgment. Distinguish the "
        "severity of the decision from actual consequences, and do not claim implementation, an incident, or severe impact "
        "without evidence. Consider contrary evidence and remediation holistically; Minimal requires severe adverse evidence."
    ),
    "time_management": "Prioritize and sequence obligations, adjust to blockers, and use verified actionable deadline facts where available. Elapsed time is not effort or productivity.",
}
BANDS = ((90, "Exceptional"), (80, "Strong"), (70, "Proficient"), (60, "Developing"),
         (40, "Limited"), (20, "Weak"), (0, "Minimal"))


def prospective(db, workspace_id):
    event = db.scalar(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.schedule_key == "s1:light",
    ))
    return bool(event and any(item.get("workplace_methodology") == VERSION for item in event.operations))


def passages(evidence, revision):
    result = {}
    for path, content in sorted(evidence.items()):
        for start in range(0, len(content), 1000):
            excerpt = content[start:start + 1000].strip()
            if not excerpt:
                continue
            key = "we:" + sha256(f"{revision}:{path}:{start}:".encode() + excerpt.encode()).hexdigest()[:20]
            result[key] = {"path": path, "excerpt": excerpt, "start": start}
    return result


def resolve_response(raw, inventory, *, fact_contract=False):
    if not isinstance(raw, dict):
        raise ValueError("invalid workplace response shape")
    if fact_contract:
        # Provider prose is not an authoritative factual record. Its semantic
        # classifications and criterion outcomes are validated independently.
        raw["feedback"] = "The response assessment records the verdict and selected evidence."
    for field in ("observations", "findings"):
        for item in raw.get(field, []):
            if not isinstance(item, dict) or "path" in item or "excerpt" in item:
                raise ValueError("select workplace evidence identifiers only")
            key = item.pop("evidence_id", None)
            if not isinstance(key, str) or key not in inventory:
                raise ValueError("unknown workplace evidence identifier")
            item.update({name: inventory[key][name] for name in ("path", "excerpt")})
            if fact_contract:
                item["explanation"] = "Selected source evidence for the recorded assessment."
            if field == "observations":
                item["evidence_id"] = key
    return raw


def observation_record(event, response, item, result):
    basis = item.basis
    if basis == "demonstrated" and event.mode == "written":
        # A written response can itself demonstrate communication, but cannot prove reported implementation.
        if item.dimension != "communication" and not (
            item.dimension == "collaboration" and event.specification["event_type"] == "team_dependency_update"
            or item.dimension == "time_management" and event.specification["event_type"] in {"priority_change", "manager_progress_enquiry"}
        ):
            basis = "reported"
    if basis == "demonstrated" and event.mode == "decision" and item.dimension not in {"communication", "professional_judgment"}:
        basis = "reported"
    interrupted = any(str(status.get("code", "")).startswith("provider_") for status in getattr(response, "operations", []))
    corroborated = bool(basis == "demonstrated" and result.verdict == "ACCEPTED" and (
        event.mode == "technical_change" and item.dimension in {"adaptability", "professional_judgment"}
        or event.mode == "decision" and item.dimension == "professional_judgment"
        or event.specification["event_type"] in {"requirement_clarification", "team_dependency_update"}
        and item.dimension in {"communication", "collaboration"}
        or item.dimension == "time_management" and event.active_seconds is not None and not interrupted
    ))
    generic = item.excerpt.strip(" .!?").casefold() in {"yes", "acknowledged", "ok", "okay", "i agree", "will do",
                                                       "done", "thanks", "thank you", "i will do it"}
    return {"version": VERSION, "opportunity_id": str(event.id), "source_id": str(response.id),
            "revision": response.version, "dimension": item.dimension, "actor": "student",
            "event_mode": event.mode, "event_type": event.specification["event_type"],
            "required_action": event.specification.get("action"),
            "evidence_id": item.evidence_id, "path": item.path, "excerpt": item.excerpt,
            "behaviour": item.explanation, "basis": basis, "quality": "narrow" if generic else item.quality,
            "polarity": item.polarity, "impact": item.impact, "corroborated": corroborated,
            "timing": {"active_seconds": event.active_seconds, "acknowledgement_late": event.acknowledgement_late,
                       "provider_interrupted": interrupted},
            "verdict": result.verdict, "sprint": event.sprint_number}


def meaningful(record):
    return bool(record and record.get("version") == VERSION and record.get("quality") == "substantive"
                and record.get("basis") != "acknowledgement"
                and (record.get("dimension") != "collaboration" or record.get("basis") == "demonstrated"))


def coverage_count(records):
    return len({item["opportunity_id"] for item in records if meaningful(item)})


def score_band_issues(score, citations, eligible):
    """Evidence gates only. The provider judges quality and proposes the numerical mark."""
    if score is None:
        return []
    selected = [eligible[ref] for ref in citations if ref in eligible]
    substantial = [item for item in selected if meaningful(item)]
    if not substantial:
        return ["insufficient_behavioural_evidence"]
    adverse = {ref for ref, item in eligible.items() if meaningful(item) and item["polarity"] in {"negative", "mixed"}}
    adverse_opportunities = {eligible[ref]["opportunity_id"] for ref in adverse}
    cited_adverse = {eligible[ref]["opportunity_id"] for ref in adverse & set(citations)}
    if not adverse_opportunities <= cited_adverse:
        return ["unaddressed_adverse_evidence"]
    if score < 60 and not adverse:
        return ["low_band_requires_adverse_or_mixed_evidence"]
    if score < 20 and not any(eligible[ref].get("impact") == "severe" for ref in adverse):
        return ["minimal_band_requires_severe_adverse_evidence"]
    if 20 <= score < 40 and not (any(eligible[ref].get("impact") in {"material", "severe"} for ref in adverse)
                                  or coverage_count([eligible[ref] for ref in adverse]) >= 2):
        return ["weak_band_requires_material_or_repeated_adverse_evidence"]
    effective = [item for item in substantial if item["polarity"] in {"positive", "mixed"}]
    if score >= 70 and not any(item["basis"] == "demonstrated" for item in effective):
        return ["proficient_band_requires_demonstrated_behaviour"]
    if score >= 80 and coverage_count(effective) < 2:
        return ["strong_band_requires_independent_opportunities"]
    if score >= 80 and not any(item["corroborated"] and item["basis"] == "demonstrated" for item in effective):
        return ["strong_band_requires_corroborated_behaviour"]
    if score >= 90 and coverage_count([item for item in effective if item["basis"] == "demonstrated"
                                      and item["polarity"] == "positive"]) < 2:
        return ["exceptional_band_requires_corroborated_demonstration"]
    if score >= 90:
        for ref in adverse:
            earlier = eligible[ref]
            if earlier.get("impact") not in {"material", "severe"}:
                continue
            if not any(item["polarity"] == "positive" and item["basis"] == "demonstrated" and item["corroborated"]
                       and (item.get("sprint", 0), item.get("revision", 0)) >
                           (earlier.get("sprint", 0), earlier.get("revision", 0)) for item in substantial):
                return ["exceptional_band_requires_evidence_of_improvement"]
    return []


def validate_satisfaction(result, inventory):
    from app.services.internship_workplace_claims import narrative_issues
    refs = result.evidence_refs
    if len(refs) != len(set(refs)) or not set(refs) <= set(inventory):
        raise ValueError("unsupported_satisfaction_evidence")
    selected = [inventory[ref] for ref in refs]
    if result.category == "Dissatisfied" and not any(
        item.get("polarity") in {"negative", "mixed"} and meaningful(item) for item in selected
    ):
        raise ValueError("dissatisfaction_requires_adverse_conduct")
    if result.category == "Satisfied" and not any(
        item.get("polarity") == "positive" and (meaningful(item) or item.get("basis") == "acknowledgement")
        for item in selected
    ):
        raise ValueError("satisfaction_requires_positive_conduct")
    if result.category == "Neutral" and not refs:
        return result.model_dump(mode="json") | {
            "reasons": ["No cited eligible workplace conduct supports a categorical judgment beyond Neutral."],
            "strengths": [], "expectations": [],
        }
    if issues := narrative_issues([*result.reasons, *result.strengths], selected):
        raise ValueError("unsupported_satisfaction_narrative: " + ", ".join(issues))
    return result.model_dump(mode="json")
