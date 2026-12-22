"""Authoritative submission, evaluation, evidence history and retry lifecycle."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import (
    InternshipArtifactVersion, InternshipEvaluation, InternshipProgressionEvent, InternshipSlot, InternshipSubmission,
    InternshipSubmissionDraft, InternshipTaskSpec,
)
from app.services.baseline_lifecycle import fail, now
from app.services.internship_artifacts import ArtifactEvidence, MissingArtifactDependency, dependency_evidence
from app.services.internship_evaluator import Evaluation, EvaluationFailure, RUBRIC_VERSION, SCHEMA_VERSION, TIMEOUT, evaluate
from app.services.internship_progression import EvaluationResult, apply_evaluation
from app.services.internship_submission_evidence import EVIDENCE_CHARS, Evidence, check_text, document_evidence
from app.services.internship_tasks import evaluation_context
from app.services.internship_timing import events, exclusions, actionable_seconds, guard_action, record
from app.services.internship_workspace import owned_workspace
from app.services.onboarding_access import lock_student


class DraftUpdate(BaseModel):
    revision: int = Field(ge=0)
    document: str = Field(max_length=EVIDENCE_CHARS)


class DocumentSubmit(BaseModel):
    request_id: UUID
    revision: int = Field(ge=1)


class DraftView(BaseModel):
    revision: int
    document: str


class SubmissionView(BaseModel):
    id: UUID
    version: int
    format: Literal["document", "zip"]
    submitted_at: datetime
    manifest: list[dict]
    status: str
    failure_code: str | None = None
    outcome: str | None = None
    evaluation: Evaluation | None = None
    excluded: bool = False


class EvidenceView(BaseModel):
    task_id: UUID
    format: Literal["document", "zip"]
    draft: DraftView
    submissions: list[SubmissionView]
    can_submit: bool
    cooldown_until: datetime | None
    scores: dict[str, int | None]
    unrelated_count: int


def cooldown_minutes(attempt: int) -> int:
    if attempt <= 3:
        return 1
    if attempt <= 5:
        return 3
    return 5 if attempt <= 8 else 10


def _owned_task(db: Session, student: str, workspace_id: UUID, task_id: UUID):
    workspace = owned_workspace(db, student, workspace_id)
    spec = db.get(InternshipTaskSpec, task_id)
    slot = db.get(InternshipSlot, spec.slot_id) if spec else None
    if not slot or slot.workspace_id != workspace.id:
        fail(404, "SUBMISSION_TASK_NOT_FOUND")
    return spec, slot


def authorize_zip(db: Session, student: str, workspace_id: UUID, task_id: UUID) -> None:
    spec, _ = _owned_task(db, student, workspace_id, task_id)
    if spec.content["submission_format"] != "zip":
        fail(409, "DOCUMENT_REQUIRED")


def _draft(db: Session, task_id: UUID) -> InternshipSubmissionDraft | None:
    return db.scalar(select(InternshipSubmissionDraft).where(InternshipSubmissionDraft.task_id == task_id))


def _history(db: Session, task_id: UUID):
    return list(db.execute(select(InternshipSubmission, InternshipEvaluation).outerjoin(
        InternshipEvaluation, InternshipEvaluation.submission_id == InternshipSubmission.id,
    ).where(InternshipSubmission.task_id == task_id).order_by(InternshipSubmission.version)))


def _excluded(db: Session, workspace_id: UUID, task_id: UUID) -> bool:
    return db.scalar(select(InternshipProgressionEvent.id).where(
        InternshipProgressionEvent.workspace_id == workspace_id, InternshipProgressionEvent.kind == "task_correction",
        InternshipProgressionEvent.details["task_id"].astext == str(task_id),
    ).limit(1)) is not None


def _expire(evaluation: InternshipEvaluation) -> None:
    if evaluation.status == "evaluating" and evaluation.lease_until <= now():
        _finish(evaluation, failure="evaluation_interrupted")


def _view(submission: InternshipSubmission, evaluation: InternshipEvaluation | None, excluded: bool = False) -> SubmissionView:
    return SubmissionView(
        id=submission.id, version=submission.version, format=submission.format, submitted_at=submission.created_at,
        manifest=submission.manifest, status=evaluation.status if evaluation else "submitted",
        failure_code=evaluation.failure_code if evaluation else None, outcome=evaluation.outcome if evaluation else None,
        evaluation=Evaluation.model_validate(evaluation.result) if evaluation and evaluation.result else None,
        excluded=excluded,
    )


def _cooldown(history) -> datetime | None:
    scored = [row for _, row in history if row and row.status == "completed"]
    if not scored:
        return None
    return scored[-1].completed_at + timedelta(minutes=cooldown_minutes(len(scored)))


def _check_can_submit(db: Session, student: str, workspace_id: UUID, task_id: UUID):
    context = evaluation_context(db, student, workspace_id, task_id)
    guard_action(db, owned_workspace(db, student, workspace_id), context.sprint_number)
    if _excluded(db, workspace_id, task_id):
        fail(409, "TASK_SPECIFICATION_SUPERSEDED")
    history = _history(db, task_id)
    if history and (history[-1][1] is None or history[-1][1].status != "completed"):
        fail(409, "EVALUATE_PENDING_SUBMISSION")
    return context, history


def evidence_view(db: Session, student: str, workspace_id: UUID, task_id: UUID) -> EvidenceView:
    lock_student(db, student, require_active_student=True)
    spec, _ = _owned_task(db, student, workspace_id, task_id)
    rows = _history(db, task_id)
    for _, result in rows:
        if result:
            _expire(result)
    try:
        _check_can_submit(db, student, workspace_id, task_id)
    except HTTPException:
        can_submit = False
    else:
        can_submit = True
    draft = _draft(db, task_id)
    excluded = _excluded(db, workspace_id, task_id)
    evaluated = [row.result["score"] for _, row in rows if row and row.result and row.result["score"] is not None]
    accepted = [row.result["score"] for _, row in rows if row and row.outcome in {"APPROVED", "CONDITIONALLY_APPROVED"}]
    response = EvidenceView(
        task_id=task_id, format=spec.content["submission_format"],
        draft=DraftView(revision=draft.revision, document=draft.document) if draft else DraftView(revision=0, document=""),
        submissions=[_view(item, result, excluded) for item, result in reversed(rows)], can_submit=can_submit,
        cooldown_until=_cooldown(rows),
        scores={"initial": evaluated[0] if evaluated else None, "latest": evaluated[-1] if evaluated else None,
                "first_accepted": accepted[0] if accepted else None, "final_accepted": accepted[-1] if accepted else None},
        unrelated_count=sum(bool(result and result.outcome == "UNRELATED") for _, result in rows),
    )
    db.commit()
    return response


def save_draft(db: Session, student: str, workspace_id: UUID, task_id: UUID, payload: DraftUpdate) -> DraftView:
    check_text(payload.document)
    lock_student(db, student, require_active_student=True)
    context, _ = _check_can_submit(db, student, workspace_id, task_id)
    if context.task.submission_format != "document":
        fail(409, "DOCUMENT_NOT_ASSIGNED")
    draft = _draft(db, task_id)
    if payload.revision != (draft.revision if draft else 0):
        fail(409, "STALE_DOCUMENT_DRAFT")
    if draft:
        draft.revision += 1
        draft.document = payload.document
    else:
        draft = InternshipSubmissionDraft(task_id=task_id, revision=1, document=payload.document)
        db.add(draft)
    response = DraftView(revision=draft.revision, document=draft.document)
    db.commit()
    return response


def submit(
    db: Session, student: str, workspace_id: UUID, task_id: UUID, request_id: UUID,
    *, revision: int | None = None, archive: Evidence | None = None,
) -> SubmissionView:
    lock_student(db, student, require_active_student=True)
    _owned_task(db, student, workspace_id, task_id)
    prior = db.scalar(select(InternshipSubmission).where(
        InternshipSubmission.task_id == task_id, InternshipSubmission.request_id == request_id,
    ))
    if prior:
        if (
            prior.format != ("zip" if archive else "document")
            or (archive is not None and prior.digest != archive.digest)
            or (archive is None and prior.manifest[0].get("draft_revision") != revision)
        ):
            fail(409, "CONFLICTING_SUBMISSION_REQUEST")
        result = db.scalar(select(InternshipEvaluation).where(InternshipEvaluation.submission_id == prior.id))
        response = _view(prior, result, _excluded(db, workspace_id, task_id))
        db.commit()
        return response
    context, rows = _check_can_submit(db, student, workspace_id, task_id)
    if archive is None:
        if context.task.submission_format != "document":
            fail(409, "ZIP_REQUIRED")
        draft = _draft(db, task_id)
        if not draft or draft.revision != revision:
            fail(409, "STALE_DOCUMENT_DRAFT")
        evidence = document_evidence(draft.document)
    else:
        if context.task.submission_format != "zip":
            fail(409, "DOCUMENT_REQUIRED")
        evidence = archive
    if any(item.digest == evidence.digest for item, _ in rows):
        fail(409, "DUPLICATE_SUBMISSION")
    until = _cooldown(rows)
    if until and until > now():
        raise HTTPException(409, {"code": "REVISION_COOLDOWN", "until": until.isoformat()})
    row = InternshipSubmission(
        task_id=task_id, version=len(rows) + 1, request_id=request_id, format=context.task.submission_format,
        digest=evidence.digest, evidence=evidence.files,
        manifest=evidence.manifest if archive else [evidence.manifest[0] | {"draft_revision": revision}],
    )
    db.add(row)
    slot = db.get(InternshipSlot, context.slot_id)
    if slot.status != "conditional_pass":
        slot.status = "awaiting_evaluation"
    db.flush()
    response = _view(row, None)
    db.commit()
    return response


def _finish(operation: InternshipEvaluation, *, failure: str | None = None, model: str | None = None) -> None:
    instant = now()
    operation.operations = [*operation.operations, {
        "finished_at": instant.isoformat(), "code": failure, "model": model,
    }]
    operation.status = "failed" if failure else "completed"
    operation.completed_at = None if failure else instant
    operation.failure_code = failure
    operation.model = model
    operation.lease_token = operation.lease_until = None


async def run_evaluation(
    db: Session, student: str, workspace_id: UUID, task_id: UUID, submission_id: UUID, *, retry: bool,
) -> SubmissionView:
    lock_student(db, student, require_active_student=True)
    _owned_task(db, student, workspace_id, task_id)
    rows = _history(db, task_id)
    match = next(((item, result) for item, result in rows if item.id == submission_id), None)
    if not match:
        fail(404, "SUBMISSION_NOT_FOUND")
    submission, operation = match
    if operation:
        _expire(operation)
        if operation.status != "failed" or not retry:
            response = _view(submission, operation, _excluded(db, workspace_id, task_id))
            db.commit()
            return response
    if rows[-1][0].id != submission_id or _excluded(db, workspace_id, task_id):
        fail(409, "SUBMISSION_NO_LONGER_CURRENT")
    context = evaluation_context(db, student, workspace_id, task_id)
    if operation is None:
        operation = InternshipEvaluation(
            submission_id=submission_id, schema_version=SCHEMA_VERSION, rubric_version=RUBRIC_VERSION, operations=[],
        )
        db.add(operation)
    token = uuid4()
    operation.status = "evaluating"
    operation.schema_version = SCHEMA_VERSION
    operation.rubric_version = RUBRIC_VERSION
    operation.lease_token = token
    operation.lease_until = now() + timedelta(seconds=TIMEOUT + 30)
    operation.failure_code = None
    operation.operations = [*operation.operations, {"started_at": now().isoformat()}]
    evidence = submission.evidence
    try:
        dependencies = dependency_evidence(db, workspace_id, context.dependencies)
    except MissingArtifactDependency:
        _finish(operation, failure="evaluation_context_changed")
        response = _view(submission, operation)
        db.commit()
        return response
    payload = {
        "task_version": context.revision, "specification_version": context.specification_version,
        "task": context.task.model_dump(mode="json"), "stack": [item.model_dump(mode="json") for item in context.locked_stack],
        "dependencies": dependencies,
        "project_context": context.blueprint.scenario, "evidence": evidence, "manifest": submission.manifest,
        "rubric_version": RUBRIC_VERSION,
    }
    if len(rows) > 1:
        previous, previous_result = rows[-2]
        payload["previous"] = {
            "changed_files_before": {key: value for key, value in previous.evidence.items() if evidence.get(key) != value},
            "added_or_modified_paths": sorted(key for key, value in evidence.items() if previous.evidence.get(key) != value),
            "feedback": previous_result.result["feedback"] if previous_result and previous_result.result else [],
        }
    db.flush()
    operation_id = operation.id
    record(db, workspace_id, "delay_start", operation=str(token), lease_until=operation.lease_until.isoformat())
    db.commit()

    result = outcome = model = failure = None
    try:
        from app.services.internship_telemetry import observe, mark_published

        async with observe(db, workspace_id, token, "task_evaluation") as telemetry:
            result, outcome, model = await evaluate(context.task, payload)
            telemetry.outcome = "validated"
    except EvaluationFailure as exc:
        failure, model = exc.code, exc.model

    lock_student(db, student, require_active_student=True, allow_suspended=True)
    submission = db.get(InternshipSubmission, submission_id)
    operation = db.get(InternshipEvaluation, operation_id)
    _expire(operation)
    excluded = _excluded(db, workspace_id, task_id)
    if operation.lease_token == token:
        record(db, workspace_id, "delay_end", operation=str(token))
        workspace = owned_workspace(db, student, workspace_id)
        recorded_pause = workspace.status == "paused" and any(
            row.kind in {"pause_start", "suspension_start"} for row in events(db, workspace_id))
        if recorded_pause and not failure and not excluded:
            _finish(operation, failure="publication_deferred", model=model)
            operation.operations = [*operation.operations, {"deferred_result": result.model_dump(mode="json"),
                                                          "outcome": outcome, "model": model, "correlation_id": str(token)}]
        else:
            try:
                evaluation_context(db, student, workspace_id, task_id)
            except HTTPException:
                failure = "evaluation_context_changed"
            if excluded:
                failure = "task_specification_superseded"
            if failure:
                _finish(operation, failure=failure, model=model)
            else:
                _publish(db, student, workspace_id, context, submission, operation, result, outcome, model)
                if operation.status == "completed":
                    mark_published(db, token)
    response = _view(submission, operation, excluded)
    db.commit()
    return response


def _publish(db, student, workspace_id, context, submission, operation, result, outcome, model):
    task_id = context.task_id
    try:
        with db.begin_nested():
            _finish(operation, model=model)
            operation.result = result.model_dump(mode="json")
            operation.outcome = outcome
            if outcome in {"UNRELATED", "SUPERFICIAL"}:
                if outcome == "UNRELATED":
                    from app.services.internship_workplace_handoff import record_repeated_unrelated

                    record_repeated_unrelated(db, workspace_id, context.sprint_number, task_id, operation.id)
                slot = db.get(InternshipSlot, context.slot_id)
                if slot.status != "conditional_pass":
                    slot.status = "revision_required"
            else:
                manifest = {item["path"]: item for item in submission.manifest}
                criteria = {item.id: item for item in context.task.criteria}
                dependencies = {(item.category, item.logical_path): item
                                for values in context.dependencies.values() for item in values}
                accepted = []
                for item in result.artifacts:
                    content_hash = manifest[item.path]["sha256"]
                    dependency = dependencies.get((item.category, item.logical_path))
                    version = db.get(InternshipArtifactVersion, dependency.version_id) if dependency else None
                    accepted.append(ArtifactEvidence(
                        category=item.category, logical_path=item.logical_path, capabilities=item.capabilities,
                        content_hash=content_hash,
                        requirement_refs=list(dict.fromkeys(criteria[key].requirement_id
                                                           for key in (item.criterion_ids or [item.criterion_id]))),
                        reuse_version_id=version.id if version and version.content_hash == content_hash else None,
                    ))
                apply_evaluation(db, student, workspace_id, EvaluationResult(
                    evaluation_id=operation.id, submission_version_id=submission.id, task_id=task_id,
                    outcome=outcome, correctness_score=result.score,
                    criteria={item.criterion_id: item.status for item in result.findings},
                    next_difficulty=context.task.difficulty,
                    accepted_artifacts=tuple(accepted),
                ))
    except (HTTPException, ValueError, SQLAlchemyError):
        _finish(operation, failure="evaluation_publication_blocked", model=model)
    if operation.status != "completed":
        return
    if outcome in {"APPROVED", "CONDITIONALLY_APPROVED"}:
        rows = events(db, workspace_id)
        if context.started_at and any(row.kind == "internship_start" for row in rows) and not any(
            row.kind == "mandatory_acceptance" and row.details["task_id"] == str(task_id) for row in rows
        ):
            elapsed = actionable_seconds(context.started_at, submission.created_at,
                                         exclusions(rows, submission.created_at, task_id=task_id))
            ratio = elapsed / (context.task.expected_hours[-1] * 3600)
            label = ("within_expected" if ratio <= 1 else "slight_overrun" if ratio <= 1.25 else
                     "moderate_overrun" if ratio <= 1.5 else "significant_overrun")
            record(db, workspace_id, "mandatory_acceptance", task_id=str(task_id), actionable_seconds=elapsed,
                   ratio=ratio, observation=label)
    if outcome not in {"APPROVED", "CONDITIONALLY_APPROVED"}:
        until = _cooldown(_history(db, task_id))
        if until:
            record(db, workspace_id, "cooldown", task_id=str(task_id), until=until.isoformat())


def publish_deferred(db, student, workspace_id):
    rows = db.execute(select(InternshipSubmission, InternshipEvaluation).join(InternshipEvaluation)
                      .join(InternshipTaskSpec).join(InternshipSlot).where(
                          InternshipSlot.workspace_id == workspace_id,
                          InternshipEvaluation.failure_code == "publication_deferred"))
    for submission, operation in rows:
        saved = operation.operations[-1]
        context = evaluation_context(db, student, workspace_id, submission.task_id)
        _publish(db, student, workspace_id, context, submission, operation,
                 Evaluation.model_validate(saved["deferred_result"]), saved["outcome"], saved["model"])
        if operation.status == "completed" and saved.get("correlation_id"):
            from app.services.internship_telemetry import mark_published

            mark_published(db, UUID(saved["correlation_id"]))
