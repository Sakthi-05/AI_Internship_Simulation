from copy import deepcopy

from pydantic import Field, ValidationError

from app.schemas.internship_blueprint import StrictModel
from app.services.internship_defence_ai import Competency
from app.services.internship_telemetry import provider_phase, validation_failed, validation_passed
from app.services.internship_workplace_ai import WorkplaceFailure, request_json
from app.services.internship_workplace_behaviour import RUBRICS, VERSION, score_band_issues
from app.services.internship_workplace_claims import NARRATIVE_RULES, factual_context, narrative_issues
from app.services.internship_behavioural_facts import (
    BandPlacementJudgment, CONTRACT, SCORE_SELECTION_CONTRACT, canonical_fact, canonicalize_judgment,
    canonicalize_band_judgment, eligible_score_bands, decisive_material_rejection, inventory as fact_inventory,
    permitted_indicators,
)

COMPETENCY_PASSES = 2
MAX_COMPETENCY_JOBS = 128


class CompetencyJudgments(StrictModel):
    judgments: dict[str, object] = Field(max_length=MAX_COMPETENCY_JOBS)


def competency_jobs(references):
    return {
        f"j{index}": {"scope": scope, "competency": key, "evidence_refs": refs}
        for index, (scope, key, refs) in enumerate(
            ((scope, key, refs) for scope, records in references["eligible_competency_refs"].items()
             for key, refs in records.items()), 1
        )
    }


def judgment_schema(*, behavioural=False, technical=True):
    record = deepcopy(Competency.model_json_schema())
    record["properties"].pop("behavioural_judgment", None)
    record["properties"]["job_id"] = record["properties"].pop("id")
    record["required"].remove("id")
    record["required"].append("job_id")
    schema = CompetencyJudgments.model_json_schema()
    schema["$defs"] = {"Judgment": record}
    schema["properties"]["judgments"] = {
        "type": "array", "items": {"$ref": "#/$defs/Judgment"},
    }
    if behavioural:
        behavioural_record = BandPlacementJudgment.model_json_schema()
        schema["$defs"].update(behavioural_record.pop("$defs", {}))
        behavioural_record["properties"]["job_id"] = {"type": "string"}
        behavioural_record["required"].append("job_id")
        schema["$defs"]["BehaviouralJudgment"] = behavioural_record
        schema["properties"]["judgments"]["items"] = ({"anyOf": [{"$ref": "#/$defs/Judgment"}, {"$ref": "#/$defs/BehaviouralJudgment"}]}
                                                        if technical else {"$ref": "#/$defs/BehaviouralJudgment"})
        if not technical:
            schema["$defs"].pop("Judgment")
    return schema


def normalize_judgments(raw):
    if not isinstance(raw, dict) or set(raw) != {"judgments"}:
        raise ValueError("invalid judgment envelope")
    rows = raw["judgments"]
    if not isinstance(rows, list) or len(rows) > MAX_COMPETENCY_JOBS:
        raise ValueError("invalid judgment collection")
    judgments = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("job_id"), str):
            raise ValueError("invalid judgment job identifier")
        key = row["job_id"]
        judgments[key] = None if key in judgments else {
            field: value for field, value in row.items() if field != "job_id"
        }
    return {"judgments": judgments}


def collect_judgments(pending, judgments, known_refs):
    accepted, issues = {}, {}
    for key, job in pending.items():
        raw = judgments.get(key)
        if key not in judgments:
            issues[key] = ["missing_judgment"]
            continue
        if not isinstance(raw, dict) or "id" in raw:
            issues[key] = ["invalid_judgment_shape"]
            continue
        if job.get("fact_contract") == CONTRACT:
            try:
                canonicalize = canonicalize_band_judgment if job.get("score_selection_contract") == SCORE_SELECTION_CONTRACT else canonicalize_judgment
                accepted[key] = Competency.model_validate(canonicalize(raw, job)).model_dump(mode="json")
            except ValidationError:
                issues[key] = ["invalid_structured_behavioural_judgment"]
            except ValueError as exc:
                issues[key] = str(exc).split(",")
            continue
        if "behavioural_judgment" in raw:
            issues[key] = ["unexpected_backend_owned_behavioural_judgment"]
            continue
        failures = []
        if raw.get("strength") == "Insufficient":
            if "score" not in raw or raw["score"] is not None or raw.get("evidence_refs") != []:
                failures.append("invalid_insufficient_evidence_assessment")
        else:
            score = raw.get("score")
            if score is None:
                failures.append("missing_score")
            elif type(score) is not int or not 0 <= score <= 100:
                failures.append("invalid_score")
            citations = raw.get("evidence_refs")
            if citations is None or citations == []:
                failures.append("missing_citations")
            elif isinstance(citations, list) and all(isinstance(ref, str) for ref in citations):
                if set(citations) - known_refs:
                    failures.append("unknown_evidence_reference")
                if (set(citations) & known_refs) - set(job["evidence_refs"]):
                    failures.append("out_of_scope_evidence_reference")
        if failures:
            issues[key] = failures
            continue
        try:
            record = Competency.model_validate(raw | {"id": job["competency"]})
        except ValidationError as exc:
            fields = set(Competency.model_fields) - {"id"}
            issues[key] = sorted({
                f"invalid_{error['loc'][0]}:{error['type']}"
                if error["loc"] and error["loc"][0] in fields else "invalid_judgment_field"
                for error in exc.errors()
            })
            continue
        record.evidence_refs = list(dict.fromkeys(record.evidence_refs))
        if "behavioural_evidence" in job:
            if record.score is None:
                # An insufficient judgment has no citations. It cannot establish a
                # student deficiency or a factual claim about conduct.
                record.justification = "Eligible workplace evidence did not support a proficiency judgment."
                record.strengths = []
                record.gaps = []
                record.recommendations = []
            failures = score_band_issues(record.score, record.evidence_refs, job["behavioural_evidence"])
            failures += narrative_issues([record.justification, *record.strengths, *record.gaps],
                                         [job["behavioural_evidence"][ref] for ref in record.evidence_refs
                                          if ref in job["behavioural_evidence"]])
            if failures:
                issues[key] = failures
                continue
        accepted[key] = record.model_dump(mode="json")
    return accepted, issues


async def assess_competencies(references, context, binding):
    jobs = competency_jobs(references)
    for job in jobs.values():
        job["competency_definition"] = context.get("competency_definitions", {}).get(job["competency"])
    if len(jobs) > MAX_COMPETENCY_JOBS:
        return None, None, "competency_plan_exceeds_request_capacity"
    inventory = context.get("evidence", {})
    known_refs = set(inventory)
    if any(set(job["evidence_refs"]) - known_refs for job in jobs.values()):
        return None, None, "competency_evidence_inventory_mismatch"
    if context.get("workplace_methodology") == VERSION:
        for job in jobs.values():
            if job["competency"] in RUBRICS:
                job["competency_definition"] = RUBRICS[job["competency"]]
                job["behavioural_evidence"] = {ref: inventory[ref]["behaviour"]
                                                for ref in job["evidence_refs"] if inventory[ref].get("behaviour")}
                job["fact_contract"] = CONTRACT
                job["score_selection_contract"] = SCORE_SELECTION_CONTRACT
                job["eligible_bands"] = eligible_score_bands(job["competency"], job["behavioural_evidence"])
                job["unassessed_allowed"] = not decisive_material_rejection(job["behavioural_evidence"].values())
                job["facts"] = fact_inventory(job["behavioural_evidence"])
                job["allowed_indicators"] = permitted_indicators(job["competency"], job["behavioural_evidence"].values())
                job["fact_indicator_options"] = {key: permitted_indicators(job["competency"], [job["behavioural_evidence"][fact["source_ref"]]])
                                                  for key, fact in job["facts"].items()}
        inventory = {ref: ({"kind": "workplace", "sprint": source.get("sprint", source["behaviour"].get("sprint")),
                            "canonical_fact": canonical_fact(ref, source["behaviour"]),
                            "factual_context": factual_context(source["behaviour"])}
                           if source.get("behaviour") else source) for ref, source in inventory.items()}
    retained, issues = {}, {}
    model = None
    for cycle in range(1, COMPETENCY_PASSES + 1):
        pending = {key: job for key, job in jobs.items() if key not in retained}
        if not pending:
            break
        needed = {ref for job in pending.values() for ref in job["evidence_refs"]}
        with provider_phase("defence_competencies", cycle, cycle > 1):
            try:
                batch, model = await request_json(
                    CompetencyJudgments,
                    {"stack": context["stack"], "sprint": context["sprint"], "assessment_binding": binding,
                     "jobs": {key: {field: value for field, value in job.items() if field != "behavioural_evidence"}
                              for key, job in pending.items()}, "repair": issues,
                     "evidence": {ref: inventory[ref] for ref in sorted(needed)}},
                    "Judge only the requested jobs. Each job fixes its competency and sprint or cumulative scope. "
                    "Evaluate technical jobs for correctness, depth, relevance and understanding. Workplace jobs use their distinct "
                    "behavioural rubric and evidence, never technical scores. Apply the seven score descriptors: Exceptional 90–100, "
                    "Strong 80–89, Proficient 70–79, Developing 60–69, Limited 40–59, Weak 20–39, Minimal 0–19. "
                    "A correct acknowledgement alone is insufficient for a broad score. Cite meaningful adverse/mixed evidence for each adverse opportunity, "
                    "including earlier revisions, and explain subsequent improvement. Low bands need adverse evidence; Minimal needs severe "
                    "adverse evidence; Weak needs material or repeated adverse evidence. Proficient needs demonstrated action; Strong needs "
                    "two independent effective opportunities and corroborated demonstrated behaviour; Exceptional needs two positive demonstrated independent opportunities and corroboration. "
                    "Return one array entry per requested job with its exact job_id, omitting competency identifiers. "
                    "Read the source content in evidence using the exact job evidence_refs as keys. "
                    "Historical sources are valid for cumulative jobs when listed for that job. "
                    "For a scored technical judgment return an integer from 0 to 100 and at least one cited source key "
                    "from that job. Cite source keys, not file paths, artifact versions or prior assessment IDs. "
                    "Prior observations provide context and do not independently establish a score. "
                    "If eligible content cannot support a technical judgment, return strength Insufficient, score null and "
                    "evidence_refs []. Never invent evidence. " + (
                        " For a job marked behavioural-facts-v1, use only job_id, band_choice, position, fact_ids and indicators. Select exactly one choice from eligible_bands; if only one choice exists use that choice. Position is an integer offset from its lower bound, between zero and position_max inclusive. Higher offsets indicate stronger performance within that band. Never choose an unlisted band. "
                        "Select eligible fact IDs and for each selected fact return one or more {fact_id, indicator} pairs from fact_indicator_options. The backend renders sourced facts and qualitative interpretations. "
                        "No factual prose, score explanation, evidence_refs, strength, gaps or recommendations for these jobs. "
                        "Use null band_choice and null position with empty selections only when unassessed_allowed and evidence cannot support a score. "
                        "A wholly adverse material rejected professional decision without effective counterevidence "
                        "must use Weak (or Minimal only if severe). Preserve prior adverse evidence and consider actual improvement. "
                        + NARRATIVE_RULES if any(job.get("fact_contract") for job in pending.values()) else ""),
                    response_schema=judgment_schema(behavioural=any(job.get("fact_contract") for job in pending.values()),
                                                    technical=any(not job.get("fact_contract") for job in pending.values())), normalize=normalize_judgments,
                )
            except WorkplaceFailure as exc:
                if exc.code.startswith("provider_"):
                    return None, exc.model or model, exc.code
                issues = {key: ["invalid_judgment_response"] for key in pending}
                continue
            accepted, issues = collect_judgments(pending, batch.judgments, known_refs)
            retained.update(accepted)
            if issues:
                validation_failed("incomplete_competency_judgments", detail={
                    "jobs": issues,
                    "job_scope": {key: {"competency": pending[key]["competency"], "scope": pending[key]["scope"],
                                        "eligible_refs": pending[key]["evidence_refs"]} for key in issues},
                })
            else:
                validation_passed()
    if len(retained) != len(jobs):
        return None, model, "incomplete_competency_judgments"
    records = {scope + "_competencies": [] for scope in references["eligible_competency_refs"]}
    for key, job in jobs.items():
        records[job["scope"] + "_competencies"].append(retained[key])
    for scope, eligible in references["eligible_competency_refs"].items():
        for key in sorted(set(references["all_competency_ids"]) - eligible.keys()):
            records[scope + "_competencies"].append({
                "id": key, "strength": "Insufficient", "score": None,
                "justification": "No eligible evidence was available.", "strengths": [], "gaps": [],
                "recommendations": [], "evidence_refs": [],
            })
    return records, model, None
