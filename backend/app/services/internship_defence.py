"""Server-authoritative written defence and atomic sprint publication."""

import re
from datetime import timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import InternshipDefence, InternshipSprint
from app.services.baseline_lifecycle import fail, now
from app.services.internship_defence_ai import (
    ASSESSMENT_PROMPT, QUESTION_PROMPT, AssessmentResponse, QuestionSet, assessment_reference_scope,
    assessment_wire_schema, complete_assessment, question_wire_schema, valid_questions, validate_assessment,
)
from app.services.internship_defence_evidence import freeze_evidence, technical_context
from app.services.internship_framework import COMMON_COMPETENCIES
from app.services.internship_timing import record
from app.services.internship_progression import FinalizedSprintReview, apply_sprint_review
from app.services.internship_workplace_ai import (
    TIMEOUT, WorkplaceFailure, finish_operation, request_json, start_operation,
)
from app.services.internship_workplace_handoff import DIMENSIONS
from app.services.technical_skill_catalogue import list_active_role_skills
from app.services.internship_workspace import owned_workspace
from app.services.onboarding_access import lock_student


class SaveAnswer(BaseModel):
    revision: int = Field(ge=0)
    answer: str = Field(max_length=2000)


def _load(db, student, workspace_id, sprint, *, allow_suspended=False):
    lock_student(db, student, require_active_student=True, allow_suspended=allow_suspended)
    workspace = owned_workspace(db, student, workspace_id)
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
    if not sprint or workspace.status != "sprint_review" or sprint.status != "review":
        fail(409, "SPRINT_DEFENCE_NOT_ELIGIBLE")


def _view(row):
    if row is None:
        return None
    labels = (dict(COMMON_COMPETENCIES) | {item.id: item.name for item in list_active_role_skills()}
              | {key: key.replace("_", " ").title() for key in DIMENSIONS})
    ids = set(COMMON_COMPETENCIES) | set(DIMENSIONS) | set(row.evidence["skills"])
    return {
        "id": row.id, "status": row.status, "sprint": row.sprint_number,
        "started_at": row.started_at.astimezone(timezone.utc) if row.started_at else None,
        "deadline_at": row.deadline_at.astimezone(timezone.utc) if row.deadline_at else None,
        "finalized_at": row.finalized_at.astimezone(timezone.utc) if row.finalized_at else None,
        "server_time": now(), "failure_code": row.failure_code, "answer_revision": row.answer_revision,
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
    response = _view(row)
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


async def _request(schema, context, prompt, validate, *, response_schema=None):
    failure = None
    diagnostic = None
    model = None
    for _ in range(2):
        try:
            result, model = await request_json(schema, context | {"contract_diagnostic": diagnostic or failure}, prompt,
                                               response_schema=response_schema)
            return validate(result), model, None
        except WorkplaceFailure as exc:
            failure, model = exc.code, exc.model or model
            diagnostic = exc.diagnostic
            if failure.startswith("provider_"):
                break
        except ValueError as exc:
            from app.services.internship_telemetry import validation_failed

            code = str(exc)
            failure = code if re.fullmatch(r"[a-z][a-z0-9_]{0,58}", code) else "invalid_assessment_contract"
            validation_failed(failure)
            diagnostic = None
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
                                                  response_schema=question_wire_schema(evidence))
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
    row.answers = row.answers | {question_id: payload.answer}
    row.answer_revision += 1
    return _commit(db, row)


def submit(db, student, workspace_id, sprint, revision: int):
    workspace, row = _load(db, student, workspace_id, sprint)
    if not row or not row.started_at:
        fail(409, "SPRINT_DEFENCE_NOT_STARTED")
    if row.status == "started":
        _require_review(db, workspace, sprint)
        if revision != row.answer_revision:
            fail(409, "SPRINT_DEFENCE_STALE_ANSWER")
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
    previous = list(db.scalars(select(InternshipDefence).where(
        InternshipDefence.workspace_id == workspace.id, InternshipDefence.sprint_number < sprint,
        InternshipDefence.status == "reviewed",
    ).order_by(InternshipDefence.sprint_number)))
    evidence, questions, answers = row.evidence, row.questions, row.answers
    prior_sources = {
        f"s{item.sprint_number}:{key}": value
        for item in previous for key, value in item.evidence["sources"].items()
    }
    references = assessment_reference_scope(evidence, prior_sources)
    technical = technical_context(evidence)
    for task in technical["tasks"]:
        task["specification"] = {key: task["specification"][key] for key in ("title", "objective", "difficulty")}
    context = technical | references | {
        "questions": questions, "answers": answers,
        "workplace_observations": {key: item["observation"] for key, item in evidence["sources"].items()
                                   if item["scope"] == "workplace"},
        "prior_workplace_observations": {key: item["observation"] for key, item in prior_sources.items()
                                         if item["scope"] == "workplace"},
        "required_competency_ids": sorted(set(evidence["skills"]) | set(COMMON_COMPETENCIES) | set(DIMENSIONS)),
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
    start_operation(row, token, now() + timedelta(seconds=2 * TIMEOUT + 30))
    row.status = "evaluating"
    record(db, workspace_id, "delay_start", operation=str(token), lease_until=row.lease_until.isoformat())
    db.commit()

    from app.services.internship_telemetry import mark_published, observe

    async with observe(db, workspace_id, token, "sprint_assessment") as telemetry:
        assessment, model, failure = await _request(
            AssessmentResponse, context, ASSESSMENT_PROMPT,
            lambda result: validate_assessment(complete_assessment(result, evidence, references),
                                               evidence, questions, answers, prior_sources),
            response_schema=assessment_wire_schema(references, evidence["timing_available"]),
        )
        telemetry.outcome = failure or "validated"

    workspace, row = _load(db, student, workspace_id, sprint, allow_suspended=True)
    if row.lease_token == token:
        record(db, workspace_id, "delay_end", operation=str(token))
        if workspace.status == "paused" and not failure:
            finish_operation(row, "evaluation_failed", "publication_deferred", model,
                             deferred_assessment=assessment, correlation_id=str(token))
            return _commit(db, row)
        if workspace.status != "sprint_review":
            failure = "workplace_context_changed"
        if failure:
            finish_operation(row, "evaluation_failed", failure, model)
        else:
            _publish_assessment(db, student, row, assessment, model)
            mark_published(db, token)
    return _commit(db, row)


def _publish_assessment(db, student, row, assessment, model):
    row.assessment = assessment
    finish_operation(row, "reviewed", model=model)
    apply_sprint_review(db, student, row.workspace_id, FinalizedSprintReview(
        review_id=row.id, sprint_number=row.sprint_number,
        next_difficulty=assessment["adaptation"]["difficulty"] if assessment["adaptation"] else None,
    ))


def publish_deferred_review(db, student, workspace):
    if workspace.status != "sprint_review":
        return
    row = db.scalar(select(InternshipDefence).where(InternshipDefence.workspace_id == workspace.id,
                                                   InternshipDefence.failure_code == "publication_deferred"))
    if row:
        _require_review(db, workspace, row.sprint_number)
        record = row.operations[-1]
        _publish_assessment(db, student, row, record["deferred_assessment"], record["model"])
        if record.get("correlation_id"):
            from app.services.internship_telemetry import mark_published

            mark_published(db, UUID(record["correlation_id"]))
