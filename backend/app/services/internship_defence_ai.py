"""Generate and validate grounding-sensitive review responses."""

from copy import deepcopy
from typing import Annotated, Literal

from pydantic import Field, StrictInt

from app.schemas.internship_blueprint import Detail, Details, ShortText, StrictModel
from app.schemas.internship_task import Difficulty
from app.services.internship_framework import COMMON_COMPETENCIES, DIFFICULTIES
from app.services.internship_workplace_handoff import DIMENSIONS

Score = Annotated[StrictInt, Field(ge=0, le=100)]
Refs = Annotated[list[ShortText], Field(max_length=16)]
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


class Competency(StrictModel):
    id: ShortText
    strength: Literal["Insufficient", "Limited", "Adequate", "Extensive"]
    score: Score | None
    justification: Detail
    strengths: list[Detail]
    gaps: list[Detail]
    recommendations: list[Detail]
    evidence_refs: Refs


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


class Adaptation(StrictModel):
    difficulty: Difficulty
    rationale: Detail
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
    "Use the task ref itself as the question id, cite that same task ref, and describe a specific decision, validation, "
    "trade-off or limitation using grounded evidence. Include expected answer elements privately and valid alternatives. "
    "Keep questions distinct. Return only the specified JSON."
)
ASSESSMENT_PROMPT = (
    "Evaluate five frozen written answers and separately assess practical technical competencies, workplace behaviour, "
    "and manager satisfaction. Do not infer authorship, self-rating competence, or timing when unavailable. "
    "For unanswered questions give status unanswered, with no strengths or evidence references. "
    "Demonstrated answers explain a concrete implementation choice, validation case or technical limitation with "
    "reasoning consistent with the accepted work. Cite the answer itself. A generic assertion of testing or completion "
    "is limited. Recognize supported alternative approaches without rewarding invented details. "
    "The review_performance score reflects demonstrated technical understanding alone. Use holistic scores, never averages. "
    "For each scope return records for exactly the competency IDs in eligible_competency_refs for that scope. "
    "If their evidence is insufficient, set strength to Insufficient, score to null, and evidence_refs to an empty list. "
    "Cite only the reference IDs listed for each competency and scope. Revisions are a single task demonstration. "
    "Justify each competency separately using what its cited evidence actually demonstrates and what it does not show. "
    "A task's assigned competency label or approval alone does not establish competence. "
    "For satisfaction use only eligible_satisfaction_refs and copy timing_available verbatim. "
    "When eligible_satisfaction_refs is empty, return null satisfaction. "
    "Manager satisfaction stays separate. Macro adaptation cites only technical refs and changes difficulty at most one level. "
    "Return null adaptation in Sprint 4. At Sprint 3 include a coverage plan for every identified gap using only existing opportunities."
)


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
            key: sorted(ref for ref, source in sources.items() if key in source["competencies"]
                        and source["scope"] == ("workplace" if key in DIMENSIONS else "technical"))
            for key in sorted(competency_ids)
        }
        competence[scope] = {key: refs for key, refs in competence[scope].items() if refs}
    return {
        "eligible_technical_refs": sorted(eligible["technical"]),
        "eligible_workplace_refs": sorted(eligible["workplace"]),
        "eligible_satisfaction_refs": sorted(eligible["workplace"]),
        "eligible_competency_refs": competence,
    }


def assessment_wire_schema(references: dict, timing_available: bool) -> dict:
    schema = AssessmentResponse.model_json_schema()
    definitions = schema["$defs"]
    satisfaction_refs = references["eligible_satisfaction_refs"]
    if satisfaction_refs:
        definition = definitions["Satisfaction"]["properties"]
        definition["timing_available"] = {"type": "boolean", "const": timing_available}
        definition["evidence_refs"]["items"] = {"type": "string", "enum": satisfaction_refs}
        schema["properties"]["satisfaction"] = {"$ref": "#/$defs/Satisfaction"}
    else:
        schema["properties"]["satisfaction"] = {"type": "null"}
        definitions.pop("Satisfaction")
    for scope, eligible in references["eligible_competency_refs"].items():
        if not eligible:
            continue
        name = scope.title() + "Competency"
        definition = deepcopy(definitions["Competency"])
        definition["properties"]["id"] = {"type": "string", "enum": sorted(eligible)}
        definition["properties"]["evidence_refs"]["items"] = {
            "type": "string", "enum": sorted({ref for refs in eligible.values() for ref in refs}),
        }
        definitions[name] = definition
        schema["properties"][scope + "_competencies"]["items"] = {"$ref": f"#/$defs/{name}"}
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
            raise ValueError(f"missing_eligible_{scope}_competency")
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
        definition["properties"].update({
            "id": ref, "task_ref": ref,
            "evidence_refs": {"type": "array", "items": ref, "minItems": 1, "maxItems": 1},
        })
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
        refs = {ref for ref, data in sources.items() if key in data["competencies"]}
        opportunities = any(key in item["competencies"] for item in snapshot["sources"].values())
        scored = any(item.id == key and item.score is not None for item in assessed)
        state = "assessed" if scored else "evidence_available" if refs else "opportunity_assigned" if opportunities else "not_yet_addressed"
        result[key] = {"status": state, "needs_corroboration": len(refs) < 2}
    return result


def validate_assessment(result: SprintAssessment, snapshot: dict, questions: list, answers: dict,
                        prior_sources: dict) -> dict:
    ids = {item["id"] for item in questions}
    findings = {item.question_id: item for item in result.findings}
    if findings.keys() != ids or len(findings) != len(result.findings):
        raise ValueError("invalid_defence_findings")
    for q in questions:
        item = findings[q["id"]]
        if not answers.get(item.question_id, "").strip():
            if item.status != "unanswered" or item.strengths or item.evidence_refs:
                raise ValueError("unsupported_unanswered_finding")
        elif item.status == "unanswered" or not set(item.evidence_refs) <= {q["task_ref"], "answer:" + q["id"]}:
            raise ValueError("invalid_answer_evidence")
        elif item.status == "demonstrated":
            answer = " ".join(answers[item.question_id].lower().strip(" .!?").split())
            if "answer:" + q["id"] not in item.evidence_refs or answer in {
                "i tested edge cases", "i checked edge cases", "i tested it", "it works",
                "i tested valid input and checked a failure path against the acceptance criteria",
            }:
                raise ValueError("demonstrated_requires_specific_answer_evidence")
    if not any(value.strip() for value in answers.values()) and result.review_performance != 0:
        raise ValueError("unsupported_defence_score")

    current = snapshot["sources"]
    combined = prior_sources | current
    all_ids = set(COMMON_COMPETENCIES) | set(snapshot["skills"]) | set(DIMENSIONS)
    for records, available in ((result.sprint_competencies, current), (result.cumulative_competencies, combined)):
        if {item.id for item in records} != all_ids or len(records) != len(all_ids):
            raise ValueError("incomplete_competencies")
        for item in records:
            if item.strength == "Insufficient":
                if item.score is not None or item.evidence_refs:
                    raise ValueError("scored_insufficient_evidence")
                continue
            if item.score is None or not item.evidence_refs or any(
                ref not in available or item.id not in available[ref]["competencies"]
                or available[ref]["scope"] != ("workplace" if item.id in DIMENSIONS else "technical")
                for ref in item.evidence_refs
            ):
                raise ValueError("unsupported_competency_evidence")
    satisfaction = result.satisfaction
    if satisfaction.timing_available != snapshot["timing_available"]:
        raise ValueError("wrong_satisfaction_timing_flag")
    if any(
        ref not in current or current[ref]["scope"] != "workplace" for ref in satisfaction.evidence_refs
    ):
        raise ValueError("unsupported_satisfaction_evidence")
    if not satisfaction.evidence_refs and satisfaction.category != "Neutral":
        raise ValueError("unsupported_satisfaction_category")
    if len({item.dimension for item in result.learning}) != len(result.learning) or any(
        not item.evidence_refs or not set(item.evidence_refs) <= combined.keys() for item in result.learning
    ):
        raise ValueError("unsupported_learning_evidence")
    sprint = snapshot["sprint_number"]
    if (result.adaptation is None) != (sprint == 4):
        raise ValueError("invalid_macro_boundary")
    if result.adaptation:
        previous = snapshot["tasks"][-1]["specification"]["difficulty"]
        if abs(DIFFICULTIES.index(previous) - DIFFICULTIES.index(result.adaptation.difficulty)) > 1 or (
            not result.adaptation.evidence_refs or any(
                ref not in current or current[ref]["scope"] != "technical" for ref in result.adaptation.evidence_refs
            )
        ):
            raise ValueError("invalid_macro_adaptation")
    states = coverage(snapshot, combined, result.cumulative_competencies)
    plan_ids = {item.competency_id for item in result.coverage_plan}
    if not plan_ids <= all_ids or len(plan_ids) != len(result.coverage_plan) or (
        sprint == 3 and not {key for key, state in states.items() if state["needs_corroboration"]} <= plan_ids
    ):
        raise ValueError("incomplete_coverage_plan")
    return result.model_dump(mode="json") | {
        "coverage": states,
        "levels": {scope: {item.id: score_level(item.score) if item.score is not None else None for item in records}
                   for scope, records in (("sprint", result.sprint_competencies), ("cumulative", result.cumulative_competencies))},
    }
