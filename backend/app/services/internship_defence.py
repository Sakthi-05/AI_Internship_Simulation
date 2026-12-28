"""Server-authoritative written defence and atomic sprint publication."""

import logging
import re
from dataclasses import asdict
from datetime import timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import ApplicableSkillSnapshot, InternshipBlueprint, InternshipDefence, InternshipSlot, InternshipSprint, InternshipWorkspace, TechnicalProfileRevision
from app.services.baseline_lifecycle import fail, now
from app.services.internship_defence_ai import (
    ASSESSMENT_PROMPT, QUESTION_PROMPT, Adaptation, AssessmentResponse, QuestionSet, Satisfaction, assessment_reference_scope,
    assessment_wire_schema, complete_assessment, competency_opportunities, macro_boundary, normalize_assessment, normalize_questions, question_evidence_scope,
    question_wire_schema, valid_questions, validate_assessment, validate_macro_plan,
)
from app.services.ai.structured_response import validation_diagnostic
from app.services.internship_defence_competencies import COMPETENCY_PASSES, assess_competencies
from app.services.internship_defence_evidence import competency_evidence, freeze_evidence, technical_context
from app.services.internship_framework import COMMON_COMPETENCIES, FRAMEWORKS
from app.services.internship_timing import record
from app.services.internship_progression import (
    FinalizedSprintReview, apply_sprint_review, reconcile_sprint_review, sprint_tasks_accepted, workplace_review_blockers,
)
from app.services.internship_workplace_ai import (
    TIMEOUT, WorkplaceFailure, finish_operation, request_json, start_operation,
)
from app.services.internship_workplace_handoff import DIMENSIONS
from app.services.internship_verification import digest
from app.services.technical_skill_catalogue import list_active_role_skills
from app.services.internship_workspace import owned_workspace
from app.services.onboarding_access import lock_student
logger = logging.getLogger(__name__)


class SaveAnswer(BaseModel):
    revision: int = Field(ge=0)
    answer: str = Field(max_length=2000)


def _answer_receipt(row):
    return {"revision": row.answer_revision, "digest": digest(row.answers)}


def _answer_integrity_valid(row):
    if (not isinstance(row.answers, dict) or not isinstance(row.questions, list)
            or type(row.answer_revision) is not int or row.answer_revision < len(row.answers)
            or any(not isinstance(value, str) for value in row.answers.values())
            or not set(row.answers) <= {item["id"] for item in row.questions}):
        return False
    receipt = next((item["answer_receipt"] for item in reversed(row.operations or [])
                    if "answer_receipt" in item), None)
    # Legacy rows have no receipt; their existing frozen revision remains authoritative.
    return receipt is None or receipt == _answer_receipt(row)


def _load(db, student, workspace_id, sprint, *, allow_suspended=False):
    lock_student(db, student, require_active_student=True, allow_suspended=allow_suspended)
    workspace = owned_workspace(db, student, workspace_id)
    if not allow_suspended:
        reconcile_sprint_review(db, workspace)
    row = db.scalar(select(InternshipDefence).where(
        InternshipDefence.workspace_id == workspace_id, InternshipDefence.sprint_number == sprint,
    ).with_for_update())
    if row and row.status in ("generating", "evaluating") and row.lease_until <= now():
        state = "generation_failed" if row.status == "generating" else "evaluation_failed"
        finish_operation(row, state, "operation_interrupted")
    if row and row.status == "started" and row.deadline_at <= now():
        row.status, row.finalized_at = "submitted", row.deadline_at
    return workspace, row


def _require_review(db, workspace, sprint_number):
    sprint = db.scalar(select(InternshipSprint).where(
        InternshipSprint.workspace_id == workspace.id, InternshipSprint.number == sprint_number,
    ))
    if (sprint and workspace.status == "active" and sprint.status == "active"
            and sprint_tasks_accepted(db, workspace.id, sprint_number)
            and workplace_review_blockers(db, workspace.id, sprint_number)):
        fail(409, "WORKPLACE_RESPONSIBILITIES_PENDING")
    if not sprint or workspace.status != "sprint_review" or sprint.status != "review":
        fail(409, "SPRINT_DEFENCE_NOT_ELIGIBLE")


def _view(db, row):
    if row is None:
        return None
    labels = (dict(COMMON_COMPETENCIES) | {item.id: item.name for item in list_active_role_skills()}
              | {key: key.replace("_", " ").title() for key in DIMENSIONS})
    snapshot = db.scalar(select(ApplicableSkillSnapshot).join(
        InternshipBlueprint, InternshipBlueprint.skill_snapshot_id == ApplicableSkillSnapshot.id,
    ).join(InternshipWorkspace, InternshipWorkspace.blueprint_id == InternshipBlueprint.id).where(
        InternshipWorkspace.id == row.workspace_id,
    ))
    if snapshot is not None:
        labels.update({entry.skill_id: entry.name for entry in snapshot.skills})
    ids = set(COMMON_COMPETENCIES) | set(DIMENSIONS) | set(row.evidence["skills"])
    return {
        "id": row.id, "status": row.status, "sprint": row.sprint_number,
        "started_at": row.started_at.astimezone(timezone.utc) if row.started_at else None,
        "deadline_at": row.deadline_at.astimezone(timezone.utc) if row.deadline_at else None,
        "finalized_at": row.finalized_at.astimezone(timezone.utc) if row.finalized_at else None,
        "server_time": now(), "failure_code": row.failure_code, "answer_revision": row.answer_revision,
        "failure_kind": "processing" if row.status in {"generation_failed", "evaluation_failed"} else None,
        "answers": row.answers,
        "questions": [{"id": q["id"], "task_ref": q["task_ref"], "text": q["text"]} for q in row.questions or []]
        if row.started_at else [],
        "assessment": row.assessment,
        "competency_labels": {key: labels.get(key, key.replace("_", " ").title()) for key in sorted(ids)},
        "accepted_work": [
            {"ref": item["ref"], "title": item["specification"]["title"],
             "initial_correctness": item["initial_correctness"], "accepted_correctness": item["accepted_correctness"],
             "evidence": item["accepted_evidence"], "artifacts": item["artifacts"]}
            for item in row.evidence["tasks"]
        ],
    }


def _commit(db, row):
    response = _view(db, row)
    db.commit()
    return response


def get_defence(db, student, workspace_id, sprint):
    _, row = _load(db, student, workspace_id, sprint)
    return _commit(db, row)


def expire_due(db: Session) -> None:
    db.execute(update(InternshipDefence).where(
        InternshipDefence.status == "started", InternshipDefence.deadline_at <= now(),
    ).values(status="submitted", finalized_at=InternshipDefence.deadline_at))
    db.commit()


async def _request(schema, context, prompt, validate, *, response_schema=None, normalize=None, workspace_id=None,
                   sprint=None, operation=None):
    from app.services.internship_telemetry import provider_phase, validation_failed, validation_passed

    failure = None
    diagnostic = None
    model = None
    operation = operation or ("macro_score_reconciliation" if schema is Adaptation else
                              "defence_evaluation" if schema is AssessmentResponse else "defence_questions")
    for attempt in range(1, 3):
        try:
            with provider_phase(operation, attempt, attempt > 1):
                result, model = await request_json(schema, context | {"contract_diagnostic": diagnostic or failure}, prompt,
                                                   response_schema=response_schema, normalize=normalize)
            validated = validate(result)
            validation_passed()
            logger.info("Assessment operation=%s workspace=%s sprint=%s attempt=%s status=validated",
                        operation, workspace_id, sprint, attempt)
            return validated, model, None
        except WorkplaceFailure as exc:
            failure, model = exc.code, exc.model or model
            diagnostic = exc.diagnostic
            logger.info("Assessment operation=%s workspace=%s sprint=%s attempt=%s stage=%s issue=%s retry=%s",
                        operation, workspace_id, sprint, attempt, exc.stage or ("response_schema" if diagnostic else "provider"),
                        diagnostic or failure, attempt < 2 and not failure.startswith("provider_"))
            if failure.startswith("provider_"):
                break
        except ValueError as exc:
            diagnostic = validation_diagnostic(exc)
            failure = ("invalid_assessment_contract" if schema in (AssessmentResponse, QuestionSet)
                       or not re.fullmatch(r"[a-z][a-z0-9_]{0,58}", diagnostic) else diagnostic)
            validation_failed(failure, detail={"reason": diagnostic})
            logger.info("Assessment operation=%s workspace=%s sprint=%s attempt=%s stage=evidence_validation issue=%s retry=%s",
                        operation, workspace_id, sprint, attempt, diagnostic, attempt < 2)
    logger.info("Assessment operation=%s workspace=%s sprint=%s status=failed code=%s",
                operation, workspace_id, sprint, failure)
    return None, model, failure


async def prepare(db, student, workspace_id, sprint):
    workspace, row = _load(db, student, workspace_id, sprint)
    if row and row.status != "generation_failed":
        return _commit(db, row)
    _require_review(db, workspace, sprint)
    if not row:
        row = InternshipDefence(workspace_id=workspace_id, sprint_number=sprint,
                                evidence=freeze_evidence(db, student, workspace, sprint), answers={},
                                answer_revision=0, operations=[])
        db.add(row)
    token = uuid4()
    start_operation(row, token, now() + timedelta(seconds=2 * TIMEOUT + 30))
    row.status = "generating"
    evidence = row.evidence
    context = technical_context(evidence)
    record(db, workspace_id, "delay_start", operation=str(token), lease_until=row.lease_until.isoformat())
    db.commit()

    def validate(result):
        valid_questions(result, evidence)
        return [item.model_dump(mode="json") for item in result.questions]

    from app.services.internship_telemetry import mark_published, observe

    async with observe(db, workspace_id, token, "defence_questions") as telemetry:
        questions, model, failure = await _request(QuestionSet, context, QUESTION_PROMPT, validate,
                                                  response_schema=question_wire_schema(evidence), normalize=normalize_questions,
                                                  workspace_id=workspace_id, sprint=sprint)
        telemetry.outcome = failure or "validated"
    workspace, row = _load(db, student, workspace_id, sprint, allow_suspended=True)
    if row.lease_token == token:
        record(db, workspace_id, "delay_end", operation=str(token))
        if workspace.status not in {"sprint_review", "paused"}:
            failure = "workplace_context_changed"
        if failure:
            finish_operation(row, "generation_failed", failure, model)
        else:
            row.questions = questions
            finish_operation(row, "ready", model=model)
            mark_published(db, token)
    return _commit(db, row)


def start(db, student, workspace_id, sprint):
    workspace, row = _load(db, student, workspace_id, sprint)
    if row and row.started_at:
        return _commit(db, row)
    _require_review(db, workspace, sprint)
    from app.services.internship_timing import guard_action

    guard_action(db, workspace, sprint)
    if not row or row.status != "ready":
        fail(409, "SPRINT_DEFENCE_NOT_READY")
    row.started_at = now()
    row.deadline_at = row.started_at + timedelta(minutes=30)
    row.status = "started"
    row.operations = [*row.operations, {"answer_receipt": _answer_receipt(row)}]
    return _commit(db, row)


def save_answer(db, student, workspace_id, sprint, question_id, payload: SaveAnswer):
    workspace, row = _load(db, student, workspace_id, sprint)
    if not row or row.status != "started":
        db.commit()
        fail(409, "SPRINT_DEFENCE_ANSWER_CLOSED")
    _require_review(db, workspace, sprint)
    if question_id not in {item["id"] for item in row.questions}:
        fail(404, "SPRINT_DEFENCE_QUESTION_NOT_FOUND")
    if payload.revision != row.answer_revision:
        fail(409, "SPRINT_DEFENCE_STALE_ANSWER")
    if not _answer_integrity_valid(row):
        fail(409, "SPRINT_DEFENCE_ANSWER_INTEGRITY_UNVERIFIED")
    row.answers = row.answers | {question_id: payload.answer}
    row.answer_revision += 1
    row.operations = [entry for entry in row.operations if "answer_receipt" not in entry] + [
        {"answer_receipt": _answer_receipt(row)}
    ]
    return _commit(db, row)


def submit(db, student, workspace_id, sprint, revision: int):
    workspace, row = _load(db, student, workspace_id, sprint)
    if not row or not row.started_at:
        fail(409, "SPRINT_DEFENCE_NOT_STARTED")
    if row.status == "started":
        _require_review(db, workspace, sprint)
        if revision != row.answer_revision:
            fail(409, "SPRINT_DEFENCE_STALE_ANSWER")
        if not _answer_integrity_valid(row):
            fail(409, "SPRINT_DEFENCE_ANSWER_INTEGRITY_UNVERIFIED")
        row.status, row.finalized_at = "submitted", now()
    return _commit(db, row)


async def evaluate(db: Session, student: str, workspace_id: UUID, sprint: int):
    workspace, row = _load(db, student, workspace_id, sprint)
    if row and row.status in {"reviewed", "evaluating"}:
        return _commit(db, row)
    _require_review(db, workspace, sprint)
    from app.services.internship_timing import guard_action

    guard_action(db, workspace, sprint)
    if not row or row.status not in {"submitted", "evaluation_failed"}:
        fail(409, "SPRINT_DEFENCE_NOT_SUBMITTED")
    if not row.finalized_at or not _answer_integrity_valid(row):
        finish_operation(row, "evaluation_failed", "answer_integrity_unverified")
        return _commit(db, row)
    previous = list(db.scalars(select(InternshipDefence).where(
        InternshipDefence.workspace_id == workspace.id, InternshipDefence.sprint_number < sprint,
        InternshipDefence.status == "reviewed",
    ).order_by(InternshipDefence.sprint_number)))
    evidence, questions, answers = row.evidence, row.questions, row.answers
    prior_sources = {
        f"s{item.sprint_number}:{key}": value
        for item in previous for key, value in item.evidence["sources"].items()
    }
    blueprint = db.get(InternshipBlueprint, workspace.blueprint_id)
    try:
        opportunities = competency_opportunities(evidence, blueprint.content["slots"])
    except ValueError:
        finish_operation(row, "evaluation_failed", "defence_evidence_plan_mismatch")
        return _commit(db, row)
    references = assessment_reference_scope(evidence, prior_sources)
    answer_revision = row.answer_revision
    question_scope = question_evidence_scope(evidence, questions, answers, answer_revision)
    boundary = macro_boundary(evidence)
    next_sprint = db.scalar(select(InternshipSprint).where(
        InternshipSprint.workspace_id == workspace.id, InternshipSprint.number == sprint + 1,
    ))
    if bool(next_sprint) != boundary["required"]:
        fail(409, "SPRINT_MACRO_BOUNDARY_UNAVAILABLE")
    if next_sprint:
        next_slot = db.scalar(select(InternshipSlot).where(
            InternshipSlot.workspace_id == workspace.id, InternshipSlot.sprint_number == next_sprint.number,
            InternshipSlot.number == 1,
        ))
        if not next_slot or next_slot.status != "locked" or next_sprint.status != "locked":
            fail(409, "SPRINT_MACRO_BOUNDARY_UNAVAILABLE")
        role = db.get(TechnicalProfileRevision, blueprint.profile_revision_id).role_id
        slot = FRAMEWORKS[role].slots[next_slot.sequence - 1]
        if slot.id != next_slot.framework_slot_id:
            fail(409, "SPRINT_MACRO_BOUNDARY_UNAVAILABLE")
        boundary["next_slot"] = {
            "id": slot.id, "objective": slot.objective, "technical_outcome": slot.technical_outcome,
            "dependencies": [asdict(item) for item in slot.dependencies],
            "plan": next(item for item in blueprint.content["slots"] if item["slot_id"] == slot.id),
        }
    technical = technical_context(evidence, answers)
    for task in technical["tasks"]:
        task["specification"] = {key: task["specification"][key] for key in ("title", "objective", "difficulty")}
    context = technical | references | {
        "questions": questions, "answers": answers, "question_evidence_scope": question_scope,
        "macro_boundary": boundary,
        "defence_score_maximum": 20 * sum(entry["has_answer"] for entry in question_scope.values()),
        "workplace_observations": {key: item["observation"] for key, item in evidence["sources"].items()
                                   if item["scope"] == "workplace"},
        "prior_workplace_observations": {key: item["observation"] for key, item in prior_sources.items()
                                         if item["scope"] == "workplace"},
        "required_competency_ids": references["all_competency_ids"],
        "blueprint_task_competencies": opportunities,
        "timing_available": evidence["timing_available"], "prior_learning": [
            record for item in previous for record in item.assessment["learning"]
        ],
        "prior_grounded_assessments": [
            {"sprint": item.sprint_number,
             "competencies": [record for record in item.assessment["sprint_competencies"] if record["score"] is not None],
             "task_findings": [{"ref": task["ref"], "objective": task["specification"]["objective"],
                                "feedback": task["revisions"][-1]["finding"].get("feedback", [])}
                               for task in item.evidence["tasks"] if task["revisions"]]}
            for item in previous
        ],
    }
    token = uuid4()
    skill_snapshot = db.get(ApplicableSkillSnapshot, blueprint.skill_snapshot_id)
    competency_definitions = (
        dict(COMMON_COMPETENCIES)
        | {item.skill_id: f"{item.name}: {item.description}" for item in skill_snapshot.skills}
        | {key: key.replace("_", " ").title() for key in DIMENSIONS}
    )
    inventory = competency_evidence(evidence, questions, answers)
    from app.services.internship_workplace_behaviour import VERSION, validate_satisfaction
    workplace_versioned = evidence.get("workplace_methodology") == VERSION
    for item in previous:
        inventory.update(competency_evidence(
            item.evidence, item.questions or [], item.answers, prefix=f"s{item.sprint_number}:",
            assessment=item.assessment,
        ))
    start_operation(row, token, now() + timedelta(seconds=(4 + COMPETENCY_PASSES + (2 if workplace_versioned else 0)) * TIMEOUT + 30))
    row.status = "evaluating"
    record(db, workspace_id, "delay_start", operation=str(token), lease_until=row.lease_until.isoformat())
    db.commit()

    from app.services.internship_telemetry import mark_published, observe

    async with observe(db, workspace_id, token, "sprint_assessment") as telemetry:
        wire_schema = assessment_wire_schema(references, question_scope, boundary, synthesis=True)
        binding = {"answer_revision": answer_revision, "evidence_digest": digest([evidence, prior_sources]),
                   "answer_digest": digest(answers)}
        records, model, failure = await assess_competencies(
            references, {"stack": technical["stack"], "sprint": sprint, "evidence": inventory,
                         "competency_definitions": competency_definitions,
                         "workplace_methodology": evidence.get("workplace_methodology")}, binding,
        )
        assessment = None
        if not failure and workplace_versioned:
            conduct = {ref: source["behaviour"] for ref, source in evidence["sources"].items()
                       if source["scope"] == "workplace" and source.get("behaviour")}
            if not conduct:
                satisfaction = Satisfaction(category="Neutral", reasons=["No eligible workplace conduct evidence was available."],
                                            strengths=[], expectations=[], timing_available=evidence["timing_available"],
                                            evidence_refs=[]).model_dump(mode="json")
            else:
                from app.services.internship_behavioural_facts import SatisfactionFacts, inventory, render_satisfaction
                satisfaction_schema = SatisfactionFacts.model_json_schema()
                satisfaction, satisfaction_model, failure = await _request(
                    SatisfactionFacts, {"conduct": inventory(conduct)},
                    "Assess only recorded workplace conduct, actionable timing, responsibilities, communication, obligations and "
                    "feedback. Select Satisfied, Neutral or Dissatisfied and eligible fact IDs. Use Neutral with no selections for insufficient evidence. "
                    "The backend renders the supporting conduct. Do not supply narrative text or numerical scores. System failures are not adverse conduct.",
                    lambda value: render_satisfaction(value, conduct, evidence["timing_available"]), response_schema=satisfaction_schema,
                    workspace_id=workspace_id, sprint=sprint, operation="manager_satisfaction",
                )
                model = satisfaction_model or model
            if not failure:
                records["satisfaction"] = satisfaction
                wire_schema["properties"].pop("satisfaction")
                wire_schema["required"].remove("satisfaction")
                wire_schema["$defs"].pop("Satisfaction", None)
        if not failure:
            def canonicalize_synthesis(raw):
                if not isinstance(raw, dict) or any(field in raw for field in records):
                    raise ValueError("synthesis must omit backend-owned competency records")
                return normalize_assessment(
                    raw | records, question_scope, answers, evidence["timing_available"], boundary,
                )

            synthesis_context = context | {"verified_competencies": {key: value for key, value in records.items()
                                                                      if key != "satisfaction"}, "assessment_binding": binding}
            if workplace_versioned:
                synthesis_context.pop("eligible_satisfaction_refs", None)
                synthesis_context["verified_competencies"] = {
                    key: [item for item in values if item["id"] not in DIMENSIONS]
                    for key, values in synthesis_context["verified_competencies"].items()
                }
                synthesis_context["prior_grounded_assessments"] = [
                    row | {"competencies": [item for item in row["competencies"] if item["id"] not in DIMENSIONS]}
                    for row in context["prior_grounded_assessments"]
                ]
            assessment, synthesis_model, failure = await _request(
                AssessmentResponse, synthesis_context,
                ASSESSMENT_PROMPT.replace(
                    "For satisfaction use only eligible_satisfaction_refs. The backend supplies the authoritative timing availability. "
                    "When eligible_satisfaction_refs is empty, return null satisfaction. ",
                    "Satisfaction is assessed independently; omit satisfaction and do not use workplace scores for difficulty selection. "
                ) if workplace_versioned else ASSESSMENT_PROMPT,
                lambda result: validate_assessment(complete_assessment(result, evidence, references),
                                                   evidence, questions, answers, prior_sources, answer_revision),
                response_schema=wire_schema, normalize=canonicalize_synthesis,
                workspace_id=workspace_id, sprint=sprint,
            )
            model = synthesis_model or model
        if (assessment and boundary["required"]
                and assessment["review_performance"] != assessment["defence_scoring"]["model_score"]):
            # A changed numeric assessment invalidates any inference based on the original score.
            # Keep verified findings immutable during this bounded macro-only reconsideration.
            plan_schema = wire_schema["$defs"]["Adaptation"] | {
                "title": "Adaptation",
            }
            def checked_plan(plan):
                from app.services.internship_defence_ai import normalize_macro_adaptation

                normalize_macro_adaptation({"adaptation": plan.model_dump()}, boundary)
                return validate_macro_plan(plan, boundary, references["eligible_technical_refs"])

            plan, plan_model, failure = await _request(
                Adaptation, {
                    "macro_boundary": boundary, "stack": context["stack"], "tasks": technical["tasks"],
                    "eligible_technical_refs": references["eligible_technical_refs"],
                    "review_performance": assessment["review_performance"],
                    "findings": assessment["findings"],
                    "sprint_competencies": [item for item in assessment["sprint_competencies"]
                                           if not workplace_versioned or item["id"] not in DIMENSIONS],
                    "cumulative_competencies": [item for item in assessment["cumulative_competencies"]
                                               if not workplace_versioned or item["id"] not in DIMENSIONS],
                    "previous_recommendation": assessment["adaptation"],
                },
                "Reconsider only the next-sprint macro-adaptation using the authoritative bounded Defence score "
                "and verified findings. Preserve fixed slot and stack, cite current technical evidence, justify the "
                "allowed transition, describe scaffolding, autonomy, constraints and technical focus. "
                "A low Defence score is not a passing threshold or automatic downgrade.",
                checked_plan, response_schema=plan_schema, workspace_id=workspace_id, sprint=sprint,
            )
            model = plan_model or model
            if not failure:
                assessment["adaptation"] = plan
                assessment["defence_scoring"]["macro_reconsidered"] = True
        telemetry.outcome = failure or "validated"

    workspace, row = _load(db, student, workspace_id, sprint, allow_suspended=True)
    if row.lease_token == token:
        record(db, workspace_id, "delay_end", operation=str(token))
        if row.answer_revision != answer_revision or row.answers != answers or row.evidence != evidence or not _answer_integrity_valid(row):
            failure = "stale_answer_revision"
        if workspace.status == "paused" and not failure:
            finish_operation(row, "evaluation_failed", "publication_deferred", model,
                             deferred_assessment=assessment, correlation_id=str(token))
            logger.info("Defence publication workspace=%s sprint=%s status=deferred", workspace_id, sprint)
            return _commit(db, row)
        if workspace.status != "sprint_review" and not failure:
            failure = "workplace_context_changed"
        if failure:
            finish_operation(row, "evaluation_failed", failure, model)
        else:
            if _publish_assessment(db, student, row, assessment, model):
                mark_published(db, token)
        logger.info("Defence publication workspace=%s sprint=%s status=%s code=%s",
                    workspace_id, sprint, row.status, row.failure_code)
    return _commit(db, row)


def _publish_assessment(db, student, row, assessment, model):
    try:
        with db.begin_nested():
            row.assessment = assessment
            finish_operation(row, "reviewed", model=model)
            apply_sprint_review(db, student, row.workspace_id, FinalizedSprintReview(
                review_id=row.id, sprint_number=row.sprint_number,
                next_difficulty=assessment["adaptation"]["difficulty"] if assessment["adaptation"] else None,
            ))
    except (HTTPException, ValueError, SQLAlchemyError):
        finish_operation(row, "evaluation_failed", "review_publication_blocked", model)
        return False
    return True


def publish_deferred_review(db, student, workspace):
    if workspace.status != "sprint_review":
        return
    row = db.scalar(select(InternshipDefence).where(InternshipDefence.workspace_id == workspace.id,
                                                   InternshipDefence.failure_code == "publication_deferred"))
    if row:
        _require_review(db, workspace, row.sprint_number)
        record = row.operations[-1]
        if not _answer_integrity_valid(row):
            finish_operation(row, "evaluation_failed", "answer_integrity_unverified")
            return
        published = _publish_assessment(db, student, row, record["deferred_assessment"], record["model"])
        if published and record.get("correlation_id"):
            from app.services.internship_telemetry import mark_published

            mark_published(db, UUID(record["correlation_id"]))
