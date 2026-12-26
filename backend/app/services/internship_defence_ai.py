"""Generate and validate grounding-sensitive review responses."""

from copy import deepcopy
from hashlib import sha256
import re
from typing import Annotated, Literal

from pydantic import Field, StrictInt, StringConstraints, model_serializer

from app.schemas.internship_blueprint import Detail, Details, ShortText, StrictModel
from app.schemas.internship_task import Difficulty
from app.services.internship_framework import COMMON_COMPETENCIES, DIFFICULTIES
from app.services.internship_workplace_handoff import DIMENSIONS

Score = Annotated[StrictInt, Field(ge=0, le=100)]
Refs = Annotated[list[ShortText], Field(max_length=16)]
ANSWER_EXCERPT_LIMIT = 1200
ANSWER_EVIDENCE_LIMIT = 4
MAX_PROVIDER_EVIDENCE_SELECTIONS = 128
# The semantic holistic score remains authoritative within an evidence-aware ceiling.
# Limited and partial findings cannot exceed the existing Limited and Proficient bands.
DEFENCE_STATUS_CEILINGS = {"unanswered": 0, "limited": 59, "partial": 79, "demonstrated": 100}
DEFENCE_SCORING_VERSION = "holistic-coverage-v1"
AnswerExcerpt = Annotated[str, StringConstraints(min_length=1, max_length=ANSWER_EXCERPT_LIMIT)]
GENERIC_ANSWERS = {
    "i tested edge cases", "i checked edge cases", "i tested it", "it works",
    "i tested valid input and checked a failure path against the acceptance criteria",
}
LEARNING = {
    "critical_thinking", "decision_making", "learning_and_improvement",
    "feedback_incorporation", "technical_independence", "technical_knowledge",
}


class Question(StrictModel):
    id: ShortText
    task_ref: ShortText
    evidence_refs: Refs
    text: Detail
    expected_elements: Details
    alternatives: Annotated[list[Detail], Field(max_length=6)]


class QuestionSet(StrictModel):
    questions: Annotated[list[Question], Field(min_length=5, max_length=5)]


class AnswerFinding(StrictModel):
    question_id: ShortText
    status: Literal["unanswered", "limited", "partial", "demonstrated"]
    feedback: Detail
    strengths: list[Detail]
    missing_concepts: list[Detail]
    evidence_refs: Refs
    answer_evidence_ids: Annotated[list[ShortText], Field(max_length=ANSWER_EVIDENCE_LIMIT)] = Field(default_factory=list)
    answer_excerpts: Annotated[list[AnswerExcerpt], Field(max_length=ANSWER_EVIDENCE_LIMIT)] = Field(default_factory=list)


class Competency(StrictModel):
    id: ShortText
    strength: Literal["Insufficient", "Limited", "Adequate", "Extensive"]
    score: Score | None
    justification: Detail
    strengths: list[Detail]
    gaps: list[Detail]
    recommendations: list[Detail]
    evidence_refs: Refs
    behavioural_judgment: dict | None = None

    @model_serializer(mode="wrap")
    def serialize_competency(self, handler):
        data = handler(self)
        if self.behavioural_judgment is None:
            data.pop("behavioural_judgment", None)
        return data


class LearningObservation(StrictModel):
    dimension: Literal[
        "critical_thinking", "decision_making", "learning_and_improvement",
        "feedback_incorporation", "technical_independence", "technical_knowledge",
    ]
    state: Literal["identified", "improving", "resolved", "recurring", "persistent"]
    observation: Detail
    evidence_refs: Refs


class Satisfaction(StrictModel):
    category: Literal["Satisfied", "Neutral", "Dissatisfied"]
    reasons: Details
    strengths: list[Detail]
    expectations: list[Detail]
    timing_available: bool
    evidence_refs: Refs
    behavioural_fact_ids: list[str] | None = None

    @model_serializer(mode="wrap")
    def serialize_satisfaction(self, handler):
        data = handler(self)
        if self.behavioural_fact_ids is None:
            data.pop("behavioural_fact_ids", None)
        return data


class Adaptation(StrictModel):
    difficulty: Difficulty
    rationale: Detail
    scaffolding: Detail | None = None
    autonomy: Detail | None = None
    constraints: list[Detail] = Field(default_factory=list)
    technical_focus: Details
    evidence_refs: Refs


class CoverageAction(StrictModel):
    competency_id: ShortText
    recommendation: Detail


class SprintAssessment(StrictModel):
    findings: Annotated[list[AnswerFinding], Field(min_length=5, max_length=5)]
    review_performance: Score
    sprint_competencies: list[Competency]
    cumulative_competencies: list[Competency]
    learning: list[LearningObservation]
    satisfaction: Satisfaction
    adaptation: Adaptation | None
    coverage_plan: list[CoverageAction]
    feedback: Details


class AssessmentResponse(SprintAssessment):
    """Wire result. The server supplies neutral satisfaction when evidence is unavailable."""

    model_config = {"title": "SprintAssessment"}
    satisfaction: Satisfaction | None


QUESTION_PROMPT = (
    "Write five written technical defence questions, exactly one for each task ref task:1 through task:5. "
    "Select the task_ref and describe a specific decision, validation, "
    "trade-off or limitation using grounded evidence. Include expected answer elements privately and valid alternatives. "
    "Keep questions distinct. Return only the specified JSON."
)
ASSESSMENT_PROMPT = (
    "Evaluate five frozen written answers and separately assess practical technical competencies, workplace behaviour, "
    "and manager satisfaction. Do not infer authorship, self-rating competence, or timing when unavailable. "
    "Omit findings for questions with no saved answer; the server records these as unanswered. Include them in the holistic score. "
    "Demonstrated answers explain a concrete implementation choice, validation case or technical limitation with "
    "reasoning consistent with the accepted work. Select up to four specific answer_evidence_ids from "
    "the bounded canonical inventory for that question. Select only passages that substantiate the finding, and use limited or partial "
    "when reasoning is insufficient. Never reproduce quotations or generate identifiers. "
    "Use the canonical question keys and only the task/artifact evidence references listed for that question. "
    "The server reconstructs original passages and answer references. An artifact reference with unavailable content "
    "identifies its recorded version only; do not claim details absent from the supplied evidence samples. "
    "A generic assertion of testing or completion "
    "is limited. Recognize supported alternative approaches without rewarding invented details. "
    "The review_performance score reflects correctness, depth, relevance, alternatives, limitations and verified answer "
    "evidence alone. An incorrect or unsupported answer earns no credit for the missing understanding. "
    "Do not award Defence marks for practical task scores or for implementation evidence alone. "
    "Use a holistic score for all five questions, never an average of competency or task scores. "
    "The maximum overall score is the floor of the sum of each finding's ceiling divided by five: "
    "unanswered or unsupported by selected answer evidence 0, limited 59, partial 79, demonstrated 100. "
    "These are ceilings, not awarded marks. Choose the appropriate lower score when quality warrants it. "
    "Use this bounded Defence score and unanswered findings when considering macro-adaptation. "
    "Use verified_competencies as authoritative input for synthesis. Omit sprint_competencies and cumulative_competencies from the response. "
    "For satisfaction use only eligible_satisfaction_refs. The backend supplies the authoritative timing availability. "
    "When eligible_satisfaction_refs is empty, return null satisfaction. "
    "Undelivered, system-skipped or cancelled events and unavailable evidence cannot support negative behaviour, missed deadlines or dissatisfaction. Judgments require actual eligible observations. "
    "Manager satisfaction stays separate. Follow macro_boundary in the supplied context. When required, return an "
    "adaptation object with an allowed difficulty, rationale, scaffolding, autonomy, constraints and technical_focus. "
    "Cite current technical evidence in evidence_refs. Compare the recommended level with the nearest relevant permitted "
    "alternative using practical attempts, defects, Defence understanding and next-slot demands. A perfect score alone does "
    "not justify either an increase or a hold. If retaining after sustained mastery, explain the concrete evidence gap or "
    "next-slot constraint that favors retaining. Limited Defence understanding is an academic finding and never a progression threshold. "
    "Preserve the next slot's objective, dependency requirements and locked stack. Omit adaptation at the terminal boundary. "
    "At Sprint 3 provide a coverage_plan recommendation keyed by every required_coverage_ids entry, including competencies with no observations yet. Use only existing opportunities."
)


def macro_boundary(snapshot: dict) -> dict:
    sprint = snapshot["sprint_number"]
    previous = snapshot["tasks"][-1]["specification"]["difficulty"]
    index = DIFFICULTIES.index(previous)
    required = sprint < 4
    return {
        "current_sprint": sprint, "next_sprint": sprint + 1 if required else None,
        "required": required, "previous_difficulty": previous,
        "allowed_difficulties": list(DIFFICULTIES[max(0, index - 1):index + 2]) if required else [],
    }


def normalize_macro_adaptation(raw: dict, boundary: dict) -> None:
    if not boundary["required"]:
        if raw.get("adaptation") is not None:
            raise ValueError("adaptation: omit this field for terminal Sprint 4")
        raw["adaptation"] = None
        return
    plan = raw.get("adaptation")
    allowed = boundary["allowed_difficulties"]
    if not isinstance(plan, dict):
        raise ValueError(f"adaptation: required object for next Sprint {boundary['next_sprint']}; choose difficulty from {allowed}")
    for field in ("scaffolding", "autonomy"):
        if not isinstance(plan.get(field), str) or not plan[field].strip():
            raise ValueError(f"adaptation.{field}: provide an evidence-based recommendation")
    if not isinstance(plan.get("constraints"), list):
        raise ValueError("adaptation.constraints: provide an array of recommendations, or [] when none are needed")


def validate_macro_plan(plan: Adaptation, boundary: dict, eligible: list[str]) -> dict:
    allowed = boundary["allowed_difficulties"]
    if plan.difficulty not in allowed:
        raise ValueError(f"invalid_macro_adaptation: adaptation.difficulty must be one of {allowed}")
    if not plan.evidence_refs or not set(plan.evidence_refs) <= set(eligible):
        raise ValueError(f"invalid_macro_adaptation: adaptation.evidence_refs must select current technical evidence from {eligible}")
    return plan.model_dump(mode="json")


def _bounded_answer_spans(answer: str, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Consolidate adjacent source spans without losing selected or intervening original text."""
    if len(spans) <= ANSWER_EVIDENCE_LIMIT:
        return spans
    consolidated = []
    for start, end in spans:
        if consolidated and end - consolidated[-1][0] <= ANSWER_EXCERPT_LIMIT:
            consolidated[-1] = (consolidated[-1][0], end)
        else:
            consolidated.append((start, end))
    # Saved answers are bounded by SaveAnswer (2,000 characters). Greedy packing
    # cannot produce more than four spans at 1,200 characters within that bound.
    if len(consolidated) > ANSWER_EVIDENCE_LIMIT:
        raise ValueError("answer_evidence_inventory_exceeds_supported_capacity")
    return consolidated


def answer_passages(question_id: str, answer: str, revision: int) -> list[dict]:
    """Index bounded original spans without rewriting Markdown or source formatting."""
    if not answer.strip():
        return []
    boundaries = [0]
    in_fence = False
    for match in re.finditer(r"[^\n]*\n|[^\n]+$", answer):
        line = match.group()
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        if not in_fence:
            if not line.strip():
                boundaries.append(match.end())
            elif line.lstrip().startswith(("- ", "* ", "+ ")) or re.match(r"\s*\d+[.)]\s", line):
                boundaries.append(match.start())
    boundaries.append(len(answer))
    spans = []
    ordered = sorted(set(boundaries))
    for start, end in zip(ordered, ordered[1:]):
        while start < end:
            stop = min(end, start + ANSWER_EXCERPT_LIMIT)
            if stop < end:
                breaks = list(re.finditer(r"\n|(?<=[.!?])\s|\s", answer[start:stop]))
                if breaks and breaks[-1].end() >= ANSWER_EXCERPT_LIMIT // 2:
                    stop = start + breaks[-1].end()
            if answer[start:stop].strip():
                spans.append((start, stop))
            start = stop
    passages = []
    for start, stop in _bounded_answer_spans(answer, spans):
        passage = answer[start:stop]
        digest = sha256(f"{question_id}:{revision}:{start}:{stop}:".encode() + passage.encode()).hexdigest()[:16]
        passages.append({"id": f"ae:{digest}", "question_id": question_id,
                         "answer_id": "answer:" + question_id, "revision": revision,
                         "start": start, "end": stop, "text": passage})
    return passages


def resolve_answer_evidence(selected, entry: dict, answer: str, field: str) -> tuple[list[str], list[str]]:
    """Ingest bounded provider selections before creating strict canonical findings."""
    if not isinstance(selected, list) or len(selected) > MAX_PROVIDER_EVIDENCE_SELECTIONS or not all(
        isinstance(ref, str) for ref in selected
    ):
        raise ValueError(f"{field}: expected a bounded list of supplied IDs (maximum {MAX_PROVIDER_EVIDENCE_SELECTIONS})")
    inventory = {passage["id"]: passage for passage in entry["answer_passages"]}
    if any(ref not in inventory for ref in selected):
        raise ValueError(f"{field}: select only supplied IDs for {entry['question_id']}: {sorted(inventory)}")
    selected = list(dict.fromkeys(selected))
    # Canonical inventories never exceed the excerpt limit. No arbitrary
    # truncation of model-selected evidence is needed.
    if len(selected) > ANSWER_EVIDENCE_LIMIT:
        raise ValueError(f"{field}: canonical evidence inventory exceeds capacity")
    excerpts = []
    for ref in selected:
        passage = inventory[ref]
        text = answer[passage["start"]:passage["end"]]
        if text != passage["text"] or not text.strip() or len(text) > ANSWER_EXCERPT_LIMIT:
            raise ValueError(f"{field}: supplied evidence no longer matches the saved answer")
        excerpts.append(text)
    return selected, excerpts


def question_evidence_scope(snapshot: dict, questions: list, answers: dict, revision: int = 0) -> dict:
    tasks = {task["ref"]: task for task in snapshot.get("tasks", []) if "ref" in task}
    return {
        question["id"]: {
            "question_id": question["id"], "task_ref": question["task_ref"],
            "answer_id": "answer:" + question["id"], "has_answer": bool(answers.get(question["id"], "").strip()),
            "answer_passages": answer_passages(question["id"], answers.get(question["id"], ""), revision),
            "generic_answer": generic_answer(answers.get(question["id"], "")),
            "artifact_refs": sorted({
                f'{question["task_ref"]}:artifact:{item["version_id"]}'
                for item in tasks.get(question["task_ref"], {}).get("artifacts", [])
            }),
        }
        for question in questions
    }


def generic_answer(answer: str) -> bool:
    return " ".join(answer.lower().strip(" .!?").split()) in GENERIC_ANSWERS


def normalize_questions(raw: dict) -> dict:
    if isinstance(raw, dict) and isinstance(raw.get("questions"), list):
        for item in raw["questions"]:
            if isinstance(item, dict) and isinstance(item.get("task_ref"), str):
                item.setdefault("id", item["task_ref"])
                item.setdefault("evidence_refs", [item["task_ref"]])
    return raw


def normalize_assessment(raw: dict, scope: dict, answers: dict, timing_available: bool | None = None,
                         boundary: dict | None = None) -> dict:
    """Resolve question identity and selected original passages without inventing semantic findings."""
    if not isinstance(raw, dict):
        return raw
    if boundary is not None:
        normalize_macro_adaptation(raw, boundary)
    if timing_available is not None and isinstance(raw.get("satisfaction"), dict):
        raw["satisfaction"]["timing_available"] = timing_available
    findings = raw.get("findings")
    if isinstance(findings, dict):
        canonical = []
        for key, item in findings.items():
            if key not in scope or not isinstance(item, dict) or "question_id" in item:
                raise ValueError("findings: unknown or conflicting question key")
            canonical.append(item | {"question_id": key})
        findings = canonical
    if isinstance(findings, list):
        for index, item in enumerate(findings):
            if not isinstance(item, dict) or not isinstance(item.get("question_id"), str):
                continue
            key = item["question_id"]
            if key not in scope:
                raise ValueError(f"findings.{index}.question_id: unknown question")
            if not scope[key]["has_answer"]:
                continue
            selected = item.get("answer_evidence_ids")
            refs = item.get("evidence_refs")
            if "answer_excerpts" in item:
                raise ValueError(f"findings.{index}.answer_excerpts: select supplied answer evidence IDs instead")
            selected, excerpts = resolve_answer_evidence(
                selected, scope[key], answers.get(key, ""), f"findings.{index}.answer_evidence_ids",
            )
            item["answer_evidence_ids"] = selected
            item["answer_excerpts"] = excerpts
            if isinstance(refs, list):
                if scope[key]["answer_id"] in refs:
                    raise ValueError(f"findings.{index}.evidence_refs: answer references are derived from selected IDs")
                if selected:
                    item["evidence_refs"] = [*refs, scope[key]["answer_id"]]
            if isinstance(item.get("evidence_refs"), list):
                if all(isinstance(ref, str) for ref in item["evidence_refs"]):
                    item["evidence_refs"] = sorted(set(item["evidence_refs"]))
        # A missing answer is authoritative workflow data, not a semantic model judgment.
        findings = [item for item in findings if not isinstance(item, dict)
                    or item.get("question_id") not in scope or scope[item["question_id"]]["has_answer"]]
        findings.extend({
            "question_id": key, "status": "unanswered", "feedback": "No answer was submitted.",
            "strengths": [], "missing_concepts": [], "evidence_refs": [],
            "answer_evidence_ids": [], "answer_excerpts": [],
        } for key, entry in scope.items() if not entry["has_answer"])
        raw["findings"] = findings
    for field, identifier in (("sprint_competencies", "id"), ("cumulative_competencies", "id"),
                              ("coverage_plan", "competency_id")):
        value = raw.get(field)
        if isinstance(value, dict):
            if not all(isinstance(item, dict) and identifier not in item for item in value.values()):
                raise ValueError(f"{field}: use competency identity only as the supplied object key")
            raw[field] = [item | {identifier: key} for key, item in value.items()]
    for field in ("findings", "sprint_competencies", "cumulative_competencies"):
        if isinstance(raw.get(field), list):
            deduplicated = []
            for item in raw[field]:
                if isinstance(item, dict) and isinstance(item.get("evidence_refs"), list) and all(
                    isinstance(ref, str) for ref in item["evidence_refs"]
                ):
                    item["evidence_refs"] = sorted(set(item["evidence_refs"]))
                if item not in deduplicated:
                    deduplicated.append(item)
            raw[field] = deduplicated
    return raw


def competency_opportunities(snapshot: dict, slots: list[dict]) -> dict:
    """Check frozen task associations against the locked planning assignment."""
    start = (snapshot["sprint_number"] - 1) * 5
    assigned = slots[start:start + 5]
    if len(assigned) != len(snapshot["tasks"]) or len(assigned) != 5:
        raise ValueError("incomplete_blueprint_competency_plan")
    opportunities = {}
    for slot, task in zip(assigned, snapshot["tasks"]):
        planned = set(slot["skill_ids"]) | set(slot["competency_ids"])
        source = snapshot["sources"].get(task["ref"], {})
        if source.get("scope") != "technical" or set(source.get("competencies", [])) != planned:
            raise ValueError("frozen_evidence_blueprint_competency_mismatch")
        opportunities[task["ref"]] = sorted(planned)
    return opportunities


def competency_refs(sources: dict, key: str) -> list[str]:
    scope = "workplace" if key in DIMENSIONS else "technical"
    return sorted(ref for ref, source in sources.items()
                  if source["scope"] == scope and key in source["competencies"])


def independent_coverage(snapshot, sources, key):
    from app.services.internship_workplace_behaviour import VERSION, coverage_count

    refs = competency_refs(sources, key)
    if snapshot.get("workplace_methodology") == VERSION and key in DIMENSIONS:
        return coverage_count([sources[ref].get("behaviour") for ref in refs])
    return len(refs)


def assessment_reference_scope(snapshot: dict, prior_sources: dict) -> dict:
    current = snapshot["sources"]
    combined = prior_sources | current
    eligible = {
        group: {ref: source for ref, source in current.items() if source["scope"] == group}
        for group in ("technical", "workplace")
    }
    competency_ids = set(COMMON_COMPETENCIES) | set(snapshot["skills"]) | set(DIMENSIONS)
    competence = {}
    for scope, sources in (("sprint", current), ("cumulative", combined)):
        competence[scope] = {
            key: competency_refs(sources, key)
            for key in sorted(competency_ids)
        }
        competence[scope] = {key: refs for key, refs in competence[scope].items() if refs}
    return {
        "eligible_technical_refs": sorted(eligible["technical"]),
        "eligible_workplace_refs": sorted(eligible["workplace"]),
        "eligible_satisfaction_refs": sorted(eligible["workplace"]),
        "eligible_competency_refs": competence,
        "required_coverage_ids": sorted(
            key for key in competency_ids
            if independent_coverage(snapshot, combined, key) < 2
        ) if snapshot["sprint_number"] == 3 else [],
        "all_competency_ids": sorted(competency_ids),
    }


def assessment_wire_schema(references: dict, question_scope: dict, boundary: dict, *, synthesis=False) -> dict:
    schema = AssessmentResponse.model_json_schema()
    definitions = schema["$defs"]
    if boundary["required"]:
        schema["properties"]["adaptation"] = {"$ref": "#/$defs/Adaptation"}
        plan = definitions["Adaptation"]
        for field in ("scaffolding", "autonomy"):
            plan["properties"][field] = {"type": "string", "minLength": 1, "maxLength": 1500}
        plan["required"].extend(("scaffolding", "autonomy", "constraints"))
        plan["properties"]["difficulty"] = {"type": "string", "enum": boundary["allowed_difficulties"]}
        plan["properties"]["evidence_refs"]["minItems"] = 1
        plan["properties"]["evidence_refs"]["items"] = {"type": "string", "enum": references["eligible_technical_refs"]}
    else:
        schema["properties"].pop("adaptation")
        schema["required"].remove("adaptation")
        definitions.pop("Adaptation")
    if question_scope is not None:
        schema["properties"]["review_performance"]["maximum"] = 20 * sum(
            entry["has_answer"] for entry in question_scope.values()
        )
        finding = definitions.pop("AnswerFinding")
        finding["properties"].pop("question_id")
        finding["required"].remove("question_id")
        finding["properties"].pop("answer_excerpts")
        finding["required"].append("answer_evidence_ids")
        properties = {}
        for index, (key, entry) in enumerate(question_scope.items()):
            if not entry["has_answer"]:
                continue
            name = f"QuestionFinding{index + 1}"
            definition = deepcopy(finding)
            definition["properties"]["evidence_refs"]["items"] = {
                "type": "string", "enum": [entry["task_ref"], *entry["artifact_refs"]],
            }
            ids = [passage["id"] for passage in entry["answer_passages"]]
            definition["properties"]["answer_evidence_ids"] = {
                "type": "array", "maxItems": ANSWER_EVIDENCE_LIMIT if ids else 0,
                "items": {"type": "string", **({"enum": ids} if ids else {})},
            }
            definitions[name] = definition
            properties[key] = {"$ref": f"#/$defs/{name}"}
        schema["properties"]["findings"] = {"type": "object", "properties": properties,
                                             "required": list(properties), "additionalProperties": False}
    satisfaction_refs = references["eligible_satisfaction_refs"]
    if satisfaction_refs:
        definition = definitions["Satisfaction"]["properties"]
        definition.pop("timing_available")
        definitions["Satisfaction"]["required"].remove("timing_available")
        definition["evidence_refs"]["items"] = {"type": "string", "enum": satisfaction_refs}
        schema["properties"]["satisfaction"] = {"$ref": "#/$defs/Satisfaction"}
    else:
        schema["properties"]["satisfaction"] = {"type": "null"}
        definitions.pop("Satisfaction")
    if synthesis:
        for field in ("sprint_competencies", "cumulative_competencies"):
            schema["properties"].pop(field)
            schema["required"].remove(field)
        definitions.pop("Competency")
    if boundary["current_sprint"] == 3:
        action = definitions.pop("CoverageAction")
        action["properties"].pop("competency_id")
        action["required"].remove("competency_id")
        definitions["CoverageRecommendation"] = action
        schema["properties"]["coverage_plan"] = {
            "type": "object",
            "properties": {key: {"$ref": "#/$defs/CoverageRecommendation"}
                           for key in references["all_competency_ids"]},
            "required": references["required_coverage_ids"], "additionalProperties": False,
        }
    return schema


def complete_assessment(result: AssessmentResponse, snapshot: dict, references: dict) -> SprintAssessment:
    data = result.model_dump()
    if result.satisfaction is None:
        if references["eligible_satisfaction_refs"]:
            raise ValueError("missing_satisfaction_assessment")
        data["satisfaction"] = Satisfaction(
            category="Neutral", reasons=["No eligible workplace evidence was available."],
            strengths=[], expectations=[], timing_available=snapshot["timing_available"], evidence_refs=[],
        ).model_dump()
    all_ids = set(COMMON_COMPETENCIES) | set(snapshot["skills"]) | set(DIMENSIONS)
    for scope, eligible in references["eligible_competency_refs"].items():
        records = data[scope + "_competencies"]
        present = {item["id"] for item in records}
        if not eligible.keys() <= present:
            raise ValueError(f"missing_eligible_{scope}_competency: {scope}_competencies missing {sorted(eligible.keys() - present)}")
        for key in sorted(all_ids - present):
            records.append({
                "id": key, "strength": "Insufficient", "score": None,
                "justification": "No eligible evidence was available.", "strengths": [], "gaps": [],
                "recommendations": [], "evidence_refs": [],
            })
    return SprintAssessment.model_validate(data)


def valid_questions(result: QuestionSet, snapshot: dict) -> None:
    refs = {item["ref"] for item in snapshot["tasks"]}
    if {item.task_ref for item in result.questions} != refs:
        raise ValueError("invalid_question_task_coverage")
    if any(item.id != item.task_ref or item.evidence_refs != [item.task_ref] for item in result.questions):
        raise ValueError("invalid_question_references")
    if len({" ".join(item.text.casefold().split()) for item in result.questions}) != 5:
        raise ValueError("duplicate_question")


def question_wire_schema(snapshot: dict) -> dict:
    schema = QuestionSet.model_json_schema()
    question = schema["$defs"].pop("Question")
    positions = []
    for number, task in enumerate(snapshot["tasks"], 1):
        ref = {"type": "string", "enum": [task["ref"]]}
        definition = deepcopy(question)
        for key in ("id", "evidence_refs"):
            definition["properties"].pop(key)
            definition["required"].remove(key)
        definition["properties"]["task_ref"] = ref
        name = f"TaskQuestion{number}"
        schema["$defs"][name] = definition
        positions.append({"$ref": f"#/$defs/{name}"})
    schema["properties"]["questions"] = {"type": "array", "prefixItems": positions, "minItems": 5, "maxItems": 5}
    return schema


def score_level(score: int) -> str:
    return next(label for threshold, label in (
        (90, "Exceptional"), (80, "Strong"), (70, "Proficient"), (60, "Developing"),
        (40, "Limited"), (20, "Weak"), (0, "Minimal"),
    ) if score >= threshold)


def coverage(snapshot: dict, sources: dict, assessed: list[Competency]) -> dict:
    result = {}
    for key in set(COMMON_COMPETENCIES) | set(snapshot["skills"]) | set(DIMENSIONS):
        refs = competency_refs(sources, key)
        opportunities = any(key in item["competencies"] for item in snapshot["sources"].values())
        scored = any(item.id == key and item.score is not None for item in assessed)
        state = "assessed" if scored else "evidence_available" if refs else "opportunity_assigned" if opportunities else "not_yet_addressed"
        count = independent_coverage(snapshot, sources, key)
        result[key] = {"status": state, "needs_corroboration": count < 2}
        if snapshot.get("workplace_methodology") and key in DIMENSIONS:
            assigned = opportunities or any(key in (event.get("opportunity_plan") or {}).get("assigned_dimensions", [])
                                            for event in snapshot.get("workplace", {}).get("events", []))
            result[key] |= {"opportunity_assigned": assigned, "evidence_available": bool(refs),
                            "assessment_completed": any(item.id == key for item in assessed),
                            "proficiency_score": next((item.score for item in assessed if item.id == key), None),
                            "independent_observations": count, "evidence_sufficient": count >= 2}
            if assigned and not refs:
                result[key]["status"] = "opportunity_assigned"
    return result


def defence_score_ceiling(findings: list[AnswerFinding]) -> int:
    """Equal opportunities bound the holistic assessment without awarding marks."""
    return sum(
        DEFENCE_STATUS_CEILINGS[item.status] if item.answer_evidence_ids and item.answer_excerpts else 0
        for item in findings
    ) // 5


def validate_assessment(result: SprintAssessment, snapshot: dict, questions: list, answers: dict,
                        prior_sources: dict, revision: int = 0) -> dict:
    ids = {item["id"] for item in questions}
    findings = {item.question_id: item for item in result.findings}
    if findings.keys() != ids or len(findings) != len(result.findings):
        raise ValueError("invalid_defence_findings: findings must contain exactly one record for every question")
    scope = question_evidence_scope(snapshot, questions, answers, revision)
    for index, q in enumerate(questions):
        item = findings[q["id"]]
        refs = scope[q["id"]]
        answer = answers.get(item.question_id, "")
        excerpts = getattr(item, "answer_excerpts", [])
        inventory = {passage["id"]: passage["text"] for passage in refs["answer_passages"]}
        if any(ref not in inventory for ref in item.answer_evidence_ids) or (
            item.answer_evidence_ids and excerpts != [inventory[ref] for ref in item.answer_evidence_ids]
        ):
            raise ValueError(f"invalid_answer_evidence: findings.{index}.answer_evidence_ids do not match current revision")
        if not answers.get(item.question_id, "").strip():
            if item.status != "unanswered" or item.strengths or item.evidence_refs or excerpts:
                raise ValueError(f"unsupported_unanswered_finding: findings.{index} must be unanswered without evidence")
        elif item.status == "unanswered" or not set(item.evidence_refs) <= {
            refs["task_ref"], refs["answer_id"], *refs["artifact_refs"],
        }:
            raise ValueError(f"invalid_answer_evidence: findings.{index}.evidence_refs must belong to {q['id']}")
        elif any(excerpt not in answer for excerpt in excerpts):
            raise ValueError(f"invalid_answer_evidence: findings.{index}.answer_excerpts must be verbatim saved answer text")
        elif item.status == "demonstrated":
            if refs["answer_id"] not in item.evidence_refs or generic_answer(answer) or not any(
                len(excerpt.split()) >= 2 and not generic_answer(excerpt) for excerpt in excerpts
            ):
                raise ValueError(
                    f"demonstrated_requires_specific_answer_evidence: findings.{index} ({q['id']}) must contain "
                    "specific answer evidence; use limited or partial when the answer lacks specific reasoning"
                )
        if refs["answer_id"] in item.evidence_refs and not excerpts:
            raise ValueError(f"invalid_answer_evidence: findings.{index}.answer_excerpts is required when citing an answer")
    ceiling = defence_score_ceiling(result.findings)
    score = min(result.review_performance, ceiling)

    current = snapshot["sources"]
    combined = prior_sources | current
    all_ids = set(COMMON_COMPETENCIES) | set(snapshot["skills"]) | set(DIMENSIONS)
    for field, records, available in (("sprint_competencies", result.sprint_competencies, current),
                                       ("cumulative_competencies", result.cumulative_competencies, combined)):
        if {item.id for item in records} != all_ids or len(records) != len(all_ids):
            raise ValueError(f"incomplete_competencies: {field} must contain unique competency identifiers")
        for index, item in enumerate(records):
            if item.strength == "Insufficient":
                if item.score is not None or item.evidence_refs:
                    raise ValueError(f"scored_insufficient_evidence: {field}.{index} must have null score and no references")
                continue
            eligible = competency_refs(available, item.id)
            if item.score is None or not item.evidence_refs or not set(item.evidence_refs) <= set(eligible):
                raise ValueError(f"unsupported_competency_evidence: {field}.{index} ({item.id}) requires a score and evidence_refs from {eligible}")
            if snapshot.get("workplace_methodology") and item.id in DIMENSIONS:
                from app.services.internship_workplace_behaviour import score_band_issues
                from app.services.internship_workplace_claims import narrative_issues
                from app.services.internship_behavioural_facts import canonicalize_judgment, canonicalize_band_judgment
                if item.behavioural_judgment:
                    metadata = item.behavioural_judgment
                    job = {"competency": item.id, "behavioural_evidence": {ref: available[ref]["behaviour"]
                           for ref in eligible if available[ref].get("behaviour")}}
                    selections = {"fact_ids": metadata["fact_ids"], "indicators": metadata["indicators"]}
                    if selection := metadata.get("score_selection"):
                        expected = canonicalize_band_judgment(selections | {"band_choice": selection["band_choice"],
                                                               "position": selection["position"]}, job)
                    else:
                        expected = canonicalize_judgment(selections | {"score": item.score, "band": metadata["band"]}, job)
                    if expected != item.model_dump(mode="json"):
                        raise ValueError("behavioural_judgment_canonical_mismatch")
                    continue
                issues = score_band_issues(item.score, item.evidence_refs, {
                    ref: available[ref]["behaviour"] for ref in eligible if available[ref].get("behaviour")
                })
                if issues:
                    raise ValueError(f"unsupported_workplace_score_band: {item.id} {issues[0]}")
                if issues := narrative_issues([item.justification, *item.strengths, *item.gaps], [
                    available[ref]["behaviour"] for ref in item.evidence_refs if available[ref].get("behaviour")
                ]):
                    raise ValueError(f"unsupported_workplace_narrative: {item.id} {', '.join(issues)}")
    satisfaction = result.satisfaction
    if satisfaction.timing_available != snapshot["timing_available"]:
        raise ValueError("wrong_satisfaction_timing_flag")
    if any(
        ref not in current or current[ref]["scope"] != "workplace" for ref in satisfaction.evidence_refs
    ):
        raise ValueError("unsupported_satisfaction_evidence")
    if not satisfaction.evidence_refs and satisfaction.category != "Neutral":
        raise ValueError("unsupported_satisfaction_category")
    if snapshot.get("workplace_methodology"):
        from app.services.internship_workplace_behaviour import validate_satisfaction
        from app.services.internship_behavioural_facts import SatisfactionFacts, render_satisfaction
        conduct = {
            ref: source["behaviour"] for ref, source in current.items()
            if source["scope"] == "workplace" and source.get("behaviour")
        }
        if satisfaction.behavioural_fact_ids is not None:
            canonical = render_satisfaction(SatisfactionFacts(category=satisfaction.category, fact_ids=satisfaction.behavioural_fact_ids),
                                            conduct, snapshot["timing_available"])
            if canonical != satisfaction.model_dump(mode="json"):
                raise ValueError("satisfaction_fact_canonical_mismatch")
        else:
            result.satisfaction = Satisfaction.model_validate(validate_satisfaction(satisfaction, conduct))
    if len({item.dimension for item in result.learning}) != len(result.learning) or any(
        not item.evidence_refs or not set(item.evidence_refs) <= combined.keys() for item in result.learning
    ):
        raise ValueError("unsupported_learning_evidence")
    boundary = macro_boundary(snapshot)
    sprint = boundary["current_sprint"]
    if boundary["required"] and result.adaptation is None:
        raise ValueError(f"invalid_macro_boundary: adaptation required for next Sprint {boundary['next_sprint']}")
    if not boundary["required"] and result.adaptation is not None:
        raise ValueError("invalid_macro_boundary: terminal Sprint 4 has no adaptation")
    if result.adaptation:
        validate_macro_plan(result.adaptation, boundary,
                            sorted(ref for ref, source in current.items() if source["scope"] == "technical"))
    states = coverage(snapshot, combined, result.cumulative_competencies)
    plan_ids = {item.competency_id for item in result.coverage_plan}
    required = {key for key, state in states.items() if state["needs_corroboration"]} if sprint == 3 else set()
    if not plan_ids <= all_ids or len(plan_ids) != len(result.coverage_plan) or not required <= plan_ids:
        raise ValueError(f"incomplete_coverage_plan: missing {sorted(required - plan_ids)}, unknown {sorted(plan_ids - all_ids)}; provide unique competency recommendations")
    return result.model_dump(mode="json") | {
        **({"workplace_methodology": snapshot["workplace_methodology"]} if snapshot.get("workplace_methodology") else {}),
        "review_performance": score,
        "defence_scoring": {
            "version": DEFENCE_SCORING_VERSION, "model_score": result.review_performance,
            "ceiling": ceiling, "answered": sum(bool(answers.get(key, "").strip()) for key in ids),
            "question_count": len(ids),
        },
        "coverage": states,
        "levels": {scope: {item.id: score_level(item.score) if item.score is not None else None for item in records}
                   for scope, records in (("sprint", result.sprint_competencies), ("cumulative", result.cumulative_competencies))},
    }
