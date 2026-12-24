"""Reserve, publish and start the eligible practical task for an internship."""

from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import (
    ApplicableSkillSnapshot, InternshipDefence, InternshipEvaluation, InternshipProgressionEvent, InternshipSlot, InternshipSprint,
    InternshipSubmission, InternshipTaskOperation,
    InternshipTaskSpec, InternshipWorkspace, TechnicalProfileRevision,
)
from app.schemas.internship_blueprint import Blueprint
from app.schemas.internship_task import GeneratedTask, HOURS
from app.schemas.internship_workplace import EventProposal
from app.schemas.technology_stacks import NormalizedTechnology
from app.services.baseline_lifecycle import fail, now
from app.services.internship_artifacts import ArtifactReference, MissingArtifactDependency, resolve_dependencies
from app.services.internship_blueprint_lifecycle import owned_candidate
from app.services.internship_framework import DIFFICULTIES, FRAMEWORKS, FRAMEWORK_VERSION, TaskSlot
from app.services.internship_task_generation import (
    GENERATION_TIMEOUT, TASK_VERSION, AdaptiveTask, AdaptiveTaskWithEvent, TaskGenerationFailure, generate_verified_task,
)
from app.services.internship_verification import REVIEW_CONTRACT, checkpoint, recover
from app.services.internship_workspace import owned_workspace
from app.services.internship_workplace_events import planned_prompt, prepare_event
from app.services.onboarding_access import lock_student


class TaskView(BaseModel):
    slot_id: UUID
    framework_slot_id: str
    sequence: int
    status: str
    failure_code: str | None
    task_id: UUID | None = None
    version: int | None = None
    assigned_at: datetime | None = None
    started_at: datetime | None = None
    task: dict | None = None
    dependencies: dict[str, list[ArtifactReference]] | None = None
    adaptation: dict | None = None


class EvaluationContext(BaseModel):
    student_id: str
    workspace_id: UUID
    sprint_number: int
    role_id: str
    skill_snapshot_id: UUID
    applicable_skills: list[dict]
    locked_stack: list[NormalizedTechnology]
    blueprint: Blueprint
    slot: TaskSlot
    slot_id: UUID
    task_id: UUID
    revision: int
    specification_version: str
    task: GeneratedTask
    dependencies: dict[str, list[ArtifactReference]]
    assigned_at: datetime
    started_at: datetime | None
    status: str


class TaskCorrectionAuthorization(BaseModel):
    authorization_id: UUID
    task_id: UUID
    issue: str = Field(min_length=1, max_length=1500)


def current_slot(db: Session, workspace: InternshipWorkspace) -> InternshipSlot | None:
    return db.scalar(select(InternshipSlot).join(
        InternshipSprint,
        (InternshipSprint.workspace_id == InternshipSlot.workspace_id) & (InternshipSprint.number == InternshipSlot.sprint_number),
    ).where(
        InternshipSlot.workspace_id == workspace.id, InternshipSprint.status == "active",
        InternshipSlot.status.not_in(("locked", "accepted", "conditional_pass")),
    ).order_by(InternshipSlot.sequence).limit(1))


def _spec(db: Session, slot: InternshipSlot) -> InternshipTaskSpec | None:
    return db.scalar(select(InternshipTaskSpec).where(
        InternshipTaskSpec.slot_id == slot.id,
    ).order_by(InternshipTaskSpec.version.desc()).limit(1))


def _operation(db: Session, slot: InternshipSlot) -> InternshipTaskOperation | None:
    return db.scalar(select(InternshipTaskOperation).where(
        InternshipTaskOperation.slot_id == slot.id,
    ).order_by(InternshipTaskOperation.created_at.desc(), InternshipTaskOperation.id.desc()).limit(1))


def _view(db: Session, slot: InternshipSlot) -> TaskView:
    spec = _spec(db, slot)
    operation = _operation(db, slot)
    if operation and operation.correction_event_id and operation.status != "published":
        spec = None
    return TaskView(
        slot_id=slot.id, framework_slot_id=slot.framework_slot_id, sequence=slot.sequence, status=slot.status,
        failure_code=operation.failure_code if operation else None, task_id=spec.id if spec else None,
        version=spec.version if spec else None,
        assigned_at=spec.assigned_at.astimezone(timezone.utc) if spec else None,
        started_at=spec.started_at.astimezone(timezone.utc) if spec and spec.started_at else None,
        task=GeneratedTask.model_validate(spec.content).model_dump(mode="json", exclude={"evaluation_guidance"}) if spec else None,
        dependencies=spec.dependency_snapshot if spec else None,
        adaptation=spec.adaptation if spec else None,
    )


def _mark_failed(slot: InternshipSlot, operation: InternshipTaskOperation, code: str, attempts: tuple[dict, ...] = ()) -> None:
    slot.status = "generation_failed"
    operation.status = "failed"
    operation.failure_code = code
    operation.attempts = [*attempts, *[entry for entry in operation.attempts if "checkpoint" in entry]]
    operation.finished_at = now()


def _reconcile(db: Session, slot: InternshipSlot) -> None:
    if slot.status == "generating":
        operation = _operation(db, slot)
        if operation and operation.lease_until <= now():
            _mark_failed(slot, operation, "generation_interrupted")


def current_task(db: Session, student: str, workspace_id: UUID) -> TaskView | None:
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    from app.services.internship_progression import reconcile_sprint_review

    reconcile_sprint_review(db, workspace)
    slot = current_slot(db, workspace)
    if slot:
        _reconcile(db, slot)
        if workspace.status == "paused" and slot.status == "available":
            operation = _operation(db, slot)
            if operation and any(attempt.get("delivery_deferred") for attempt in operation.attempts):
                db.commit()
                return None
    response = _view(db, slot) if slot else None
    db.commit()
    return response


def _practical_adaptation_history(db: Session, workspace_id: UUID, sequence: int) -> list[dict]:
    """Describe earlier practical evidence without turning scores into a difficulty policy."""
    rows = db.execute(select(InternshipSlot, InternshipTaskSpec, InternshipEvaluation).join(
        InternshipTaskSpec, InternshipTaskSpec.slot_id == InternshipSlot.id,
    ).join(InternshipSubmission, InternshipSubmission.task_id == InternshipTaskSpec.id).join(
        InternshipEvaluation, InternshipEvaluation.submission_id == InternshipSubmission.id,
    ).where(
        InternshipSlot.workspace_id == workspace_id, InternshipSlot.sequence < sequence,
        InternshipSlot.status.in_(("accepted", "conditional_pass")),
        InternshipEvaluation.status == "completed",
        InternshipEvaluation.outcome.in_(("APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED")),
    ).order_by(InternshipSlot.sequence, InternshipTaskSpec.version, InternshipSubmission.version))
    attempts_by_slot = defaultdict(list)
    for slot, spec, evaluation in rows:
        if evaluation.result and evaluation.result.get("score") is not None:
            attempts_by_slot[slot.sequence].append((slot, spec, evaluation))

    history = []
    for attempts in attempts_by_slot.values():
        accepted = [row for row in attempts if row[2].outcome in ("APPROVED", "CONDITIONALLY_APPROVED")]
        if not accepted:
            continue
        slot, spec, evaluation = accepted[-1]
        initial, result = attempts[0][2].result, evaluation.result
        mandatory = {criterion["id"] for criterion in spec.content["criteria"]
                     if criterion["classification"] == "mandatory"}
        history.append({
            "slot_id": slot.framework_slot_id, "evaluation_id": str(evaluation.id),
            "objective": spec.content["objective"], "difficulty": spec.content["difficulty"],
            "initial_score": initial["score"], "accepted_score": result["score"],
            "academic_attempts": len(attempts), "outcome": evaluation.outcome,
            "initial_defects": initial["defects"], "remaining_defects": result["defects"],
            "strengths": result["strengths"],
            "mandatory_outcomes": {item["criterion_id"]: item["status"] for item in result["findings"]
                                   if item["criterion_id"] in mandatory},
            "assigned_competencies": spec.content["competency_ids"], "assigned_skills": spec.content["skill_ids"],
            "prior_adaptation": spec.adaptation,
        })
    return history


def _context(
    db: Session, workspace: InternshipWorkspace, slot: InternshipSlot, difficulty: str | None,
    *, correction: InternshipProgressionEvent | None,
) -> tuple[dict, dict, int]:
    candidate = owned_candidate(db, workspace.student_id, workspace.blueprint_id)
    revision = db.get(TechnicalProfileRevision, candidate.profile_revision_id)
    framework = FRAMEWORKS[revision.role_id]
    blueprint = Blueprint.model_validate(candidate.content)
    definition = framework.slots[slot.sequence - 1]
    plan = blueprint.slots[slot.sequence - 1]
    adaptation = None
    if slot.sequence == 1:
        difficulty = workspace.initial_difficulty
    else:
        previous_difficulty = db.scalar(select(InternshipTaskSpec.content["difficulty"].astext).join(
            InternshipSlot, InternshipSlot.id == InternshipTaskSpec.slot_id,
        ).where(
            InternshipSlot.workspace_id == workspace.id, InternshipSlot.sequence == slot.sequence - 1,
        ).order_by(InternshipTaskSpec.version.desc()).limit(1))
        if difficulty not in DIFFICULTIES or previous_difficulty not in DIFFICULTIES:
            fail(409, "AUTHORITATIVE_DIFFICULTY_REQUIRED")
        if abs(DIFFICULTIES.index(difficulty) - DIFFICULTIES.index(previous_difficulty)) > 1:
            fail(409, "INVALID_DIFFICULTY_TRANSITION")
        if not correction and slot.number > 1:
            previous_spec = db.scalar(select(InternshipTaskSpec).join(
                InternshipSlot, InternshipSlot.id == InternshipTaskSpec.slot_id,
            ).where(
                InternshipSlot.workspace_id == workspace.id, InternshipSlot.sequence == slot.sequence - 1,
            ).order_by(InternshipTaskSpec.version.desc()).limit(1))
            results = list(db.scalars(select(InternshipEvaluation).join(InternshipSubmission).where(
                InternshipSubmission.task_id == previous_spec.id, InternshipEvaluation.status == "completed",
                InternshipEvaluation.outcome.in_(("APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED")),
            ).order_by(InternshipSubmission.version)))
            accepted = [item for item in results if item.outcome != "CHANGES_REQUESTED"]
            if accepted:
                evidence = accepted[-1].result
                adaptation = {
                    "previous_difficulty": previous_difficulty,
                    "initial_correctness": results[0].result["score"], "accepted_correctness": evidence["score"],
                    "strengths": evidence["strengths"], "defects": evidence["defects"],
                    "initial_defects": results[0].result["defects"],
                    "criterion_statuses": {item["criterion_id"]: item["status"] for item in evidence["findings"]},
                    "accepted_outcome": accepted[-1].outcome,
                    "meaningful_revision": evidence["meaningful_revision"],
                    "evaluation_id": str(accepted[-1].id),
                }
    next_version = 1
    correction_context = None
    if correction:
        previous = _spec(db, slot)
        if not previous or str(previous.id) != correction.details["task_id"]:
            fail(409, "STALE_CORRECTION_AUTHORIZATION")
        dependencies = previous.dependency_snapshot
        difficulty = previous.content["difficulty"]
        next_version = previous.version + 1
        correction_context = {
            "issue": correction.details["issue"], "previous_specification": previous.content,
        }
    else:
        try:
            references = resolve_dependencies(db, workspace.id, definition.dependencies)
        except MissingArtifactDependency:
            fail(409, "ACCEPTED_ARTIFACT_REQUIRED")
        dependencies = {key: [item.model_dump(mode="json") for item in items] for key, items in references.items()}
    capability_versions = {item["version_id"] for items in dependencies.values() for item in items}
    snapshot = db.get(ApplicableSkillSnapshot, candidate.skill_snapshot_id)
    prior_slots = db.scalars(select(InternshipSlot).where(
        InternshipSlot.workspace_id == workspace.id, InternshipSlot.sequence < slot.sequence,
        InternshipSlot.status.in_(("accepted", "conditional_pass")),
    ).order_by(InternshipSlot.sequence))
    document_types = {"dataset_metadata", "technical_document", "project_readme", "architecture_description"}
    optional_zip = {"project_readme", "architecture_description", "visualization", "api_contract"}
    categories = set(definition.artifact_categories)
    submission_formats = ["zip"]
    if categories <= document_types | optional_zip:
        submission_formats = ["document", "zip"] if categories & optional_zip else ["document"]
    if correction:
        submission_formats = [previous.content["submission_format"]]
    allowed = [difficulty]
    if adaptation:
        index = DIFFICULTIES.index(adaptation["previous_difficulty"])
        allowed = list(DIFFICULTIES[max(0, index - 1):index + 2])
    workplace_event = planned_prompt(db, workspace) if adaptation else None
    prior_review = None
    if slot.sprint_number > 1 and (slot.number == 1 or adaptation):
        prior_review = db.scalar(select(InternshipDefence.assessment).where(
            InternshipDefence.workspace_id == workspace.id,
            InternshipDefence.sprint_number == slot.sprint_number - 1,
            InternshipDefence.status == "reviewed",
        ))
    if adaptation:
        adaptation["practical_history"] = _practical_adaptation_history(db, workspace.id, slot.sequence)
        if prior_review:
            adaptation["prior_sprint_review"] = {
                "sprint_number": slot.sprint_number - 1, "defence_score": prior_review["review_performance"],
                "sprint_competencies": prior_review["sprint_competencies"],
                "cumulative_competencies": prior_review["cumulative_competencies"],
                "macro_adaptation": prior_review["adaptation"],
            }
    from app.services.simulation_capabilities import CAPABILITIES

    return {
        "blueprint": blueprint.model_dump(mode="json", exclude={"slots"}),
        "simulation_capabilities": CAPABILITIES,
        "role_id": framework.role_id, "sprint": blueprint.milestones[slot.sprint_number - 1].model_dump(),
        "slot": asdict(definition), "plan": plan.model_dump(), "difficulty": difficulty,
        "allowed_difficulties": allowed, "adaptation_evidence": adaptation,
        "workplace_event": workplace_event,
        "sprint_guidance": {
            "macro_adaptation": prior_review["adaptation"],
            "coverage_plan": prior_review["coverage_plan"],
        } if prior_review else None,
        "workplace_event_schema": EventProposal.model_json_schema() if workplace_event else None,
        "hours_by_format": {fmt: HOURS[fmt][difficulty] for fmt in submission_formats},
        "hours_by_allowed_difficulty": {level: {fmt: HOURS[fmt][level] for fmt in submission_formats} for level in allowed},
        "submission_formats": submission_formats, "locked_stack": workspace.locked_stack,
        "technology_ids": [item["technology_id"] for item in workspace.locked_stack],
        "dependencies": dependencies, "dependency_version_ids": sorted(capability_versions),
        "accepted_objectives": [
            {"slot_id": item.framework_slot_id, "objective": item.coverage["objective"],
             "deferred_improvement": item.status == "conditional_pass"}
            for item in prior_slots
        ],
        "authorized_correction": correction_context,
        "skills": [
            {"id": entry.skill_id, "name": entry.name, "description": entry.description}
            for entry in snapshot.skills if entry.skill_id in plan.skill_ids
        ],
    }, dependencies, next_version


async def generate_current(
    db: Session, student: str, workspace_id: UUID, *, retry: bool = False,
    authorization: TaskCorrectionAuthorization | None = None,
) -> TaskView | None:
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    slot = current_slot(db, workspace)
    if not slot:
        if authorization:
            fail(409, "TASK_CORRECTION_BLOCKED")
        db.commit()
        return None
    _reconcile(db, slot)
    correction = None
    previous_operation = None
    eligible = slot.status == "eligible" or (retry and slot.status == "generation_failed")
    if authorization:
        existing = db.scalar(select(InternshipProgressionEvent).where(
            InternshipProgressionEvent.kind == "task_correction",
            InternshipProgressionEvent.authority_id == authorization.authorization_id,
        ))
        if existing:
            if existing.workspace_id != workspace.id or existing.details != authorization.model_dump(mode="json"):
                fail(409, "CONFLICTING_CORRECTION_AUTHORIZATION")
            corrected_spec = db.get(InternshipTaskSpec, authorization.task_id)
            response = _view(db, db.get(InternshipSlot, corrected_spec.slot_id))
            db.commit()
            return response
        current = _spec(db, slot)
        if (
            workspace.status != "active" or not current or current.id != authorization.task_id
            or slot.status not in {"available", "started", "revision_required", "awaiting_evaluation"}
            or not authorization.issue.strip()
        ):
            fail(409, "TASK_CORRECTION_BLOCKED")
        correction = InternshipProgressionEvent(
            workspace_id=workspace.id, authority_id=authorization.authorization_id, kind="task_correction",
            details=authorization.model_dump(mode="json"),
        )
        db.add(correction)
        eligible = True
    elif retry and slot.status == "generation_failed":
        previous_operation = _operation(db, slot)
        if previous_operation and previous_operation.correction_event_id:
            correction = db.get(InternshipProgressionEvent, previous_operation.correction_event_id)
    if workspace.status != "active" or not eligible:
        response = _view(db, slot)
        db.commit()
        return response
    from app.services.internship_timing import guard_action, record

    guard_action(db, workspace, slot.sprint_number)
    context, dependencies, version = _context(db, workspace, slot, slot.assigned_difficulty, correction=correction)
    candidate = owned_candidate(db, student, workspace.blueprint_id)
    binding = {
        "student": student, "workspace": workspace.id, "slot": slot.id,
        "blueprint": candidate.id, "blueprint_version": candidate.blueprint_version,
        "profile": candidate.profile_revision_id, "skills": candidate.skill_snapshot_id,
        "stack": candidate.confirmed_stack_id, "framework": candidate.framework_version,
        "active_framework_contract": FRAMEWORK_VERSION,
        "task_contract": TASK_VERSION, "review_contract": REVIEW_CONTRACT, "specification_number": version,
        "task_schema": [model.model_json_schema() for model in (GeneratedTask, AdaptiveTask, AdaptiveTaskWithEvent)],
        "correction": correction.id if correction else None,
        "context": context,
    }
    restored = recovery = None
    if previous_operation:
        entry = next((item["checkpoint"] for item in reversed(previous_operation.attempts) if "checkpoint" in item), None)
        restored, recovery = recover(entry, binding, previous_operation.id, now())
    db.flush()
    slot.status = "generating"
    operation = InternshipTaskOperation(
        slot_id=slot.id, status="generating", lease_until=now() + timedelta(seconds=GENERATION_TIMEOUT + 30),
        correction_event_id=correction.id if correction else None,
    )
    db.add(operation)
    db.flush()
    operation_id, slot_id, expires = operation.id, slot.id, operation.lease_until
    record(db, workspace_id, "delay_start", operation=str(operation_id), lease_until=operation.lease_until.isoformat())
    db.commit()

    from app.services.internship_telemetry import mark_published, observe

    saved = None

    def save_checkpoint(proposal):
        nonlocal saved
        if saved == proposal:
            return
        saved = proposal
        entries = [{"checkpoint": checkpoint(proposal, binding, operation_id, now(), expires)}] if proposal else []
        db.execute(update(InternshipTaskOperation).where(
            InternshipTaskOperation.id == operation_id, InternshipTaskOperation.status == "generating",
            InternshipTaskOperation.lease_until > now(),
        ).values(attempts=entries))
        db.commit()

    async with observe(db, workspace_id, operation_id, "task_generation") as telemetry:
        failure = verified = None
        try:
            verified = await generate_verified_task(context, restored=restored, save_checkpoint=save_checkpoint,
                                                    recovery=recovery)
        except TaskGenerationFailure as exc:
            failure = exc
        telemetry.outcome = failure.code if failure else "validated"
        attempts = failure.attempts if failure else verified.attempts
        if attempts:
            attempts[-1]["operation_provider_requests"] = len(telemetry.requests)

    lock_student(db, student, require_active_student=True, allow_suspended=True)
    workspace = owned_workspace(db, student, workspace_id)
    slot = db.get(InternshipSlot, slot_id)
    operation = db.get(InternshipTaskOperation, operation_id)
    published = False
    if slot.status == "generating" and operation.status == "generating":
        record(db, workspace_id, "delay_end", operation=str(operation_id))
        eligible_slot = current_slot(db, workspace)
        if workspace.status not in {"active", "paused"} or not eligible_slot or eligible_slot.id != slot_id or operation.lease_until <= now():
            _mark_failed(slot, operation, "generation_interrupted")
        elif failure:
            _mark_failed(slot, operation, failure.code, failure.attempts)
        else:
            operation.status = "published"
            operation.attempts = list(verified.attempts)
            if workspace.status == "paused":
                operation.attempts = [*operation.attempts, {"delivery_deferred": True}]
            operation.finished_at = now()
            mark_published(db, operation_id)
            slot.status = "available"
            published = True
            slot.assigned_difficulty = verified.task.difficulty
            db.add(InternshipTaskSpec(
                slot_id=slot_id, operation_id=operation_id, version=version, specification_version=TASK_VERSION,
                content=verified.task.model_dump(mode="json"), dependency_snapshot=dependencies,
                verification={"model": verified.model, "review": verified.review.model_dump(mode="json")}, assigned_at=now(),
                adaptation=(
                    verified.adaptation.model_dump(mode="json") | {"evaluation_id": context["adaptation_evidence"]["evaluation_id"]}
                    if verified.adaptation else None
                ),
            ))
    db.flush()
    response = None if published and workspace.status == "paused" else _view(db, slot)
    db.commit()
    if published and verified.workplace_event and workspace.status == "active":
        try:
            await prepare_event(db, student, workspace_id, combined=verified.workplace_event)
        except HTTPException:
            db.rollback()
    return response


def start_task(db: Session, student: str, workspace_id: UUID, task_id: UUID) -> TaskView:
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    slot = current_slot(db, workspace)
    spec = _spec(db, slot) if slot else None
    if not spec or spec.id != task_id:
        fail(404, "CURRENT_TASK_NOT_FOUND")
    if workspace.status != "active" or slot.status not in {"available", "started"}:
        fail(409, "TASK_START_BLOCKED")
    if slot.status == "available":
        from app.services.internship_timing import guard_action

        guard_action(db, workspace, slot.sprint_number)
        slot.status = "started"
        spec.started_at = now()
    response = _view(db, slot)
    db.commit()
    return response


def evaluation_context(db: Session, student: str, workspace_id: UUID, task_id: UUID) -> EvaluationContext:
    workspace = owned_workspace(db, student, workspace_id)
    requested = db.get(InternshipTaskSpec, task_id)
    slot = db.get(InternshipSlot, requested.slot_id) if requested else None
    if not slot or slot.workspace_id != workspace_id:
        fail(404, "CURRENT_TASK_NOT_FOUND")
    spec = _spec(db, slot) if slot else None
    if not spec or spec.id != task_id:
        fail(404, "CURRENT_TASK_NOT_FOUND")
    current = current_slot(db, workspace)
    sprint = db.scalar(select(InternshipSprint).where(
        InternshipSprint.workspace_id == workspace_id, InternshipSprint.number == slot.sprint_number,
    ))
    if (
        workspace.status != "active" or sprint.status != "active"
        or (slot.status != "conditional_pass" and (
            not current or current.id != slot.id or slot.status not in {"started", "awaiting_evaluation", "revision_required"}
        ))
    ):
        fail(409, "TASK_EVALUATION_BLOCKED")
    candidate = owned_candidate(db, student, workspace.blueprint_id)
    revision = db.get(TechnicalProfileRevision, candidate.profile_revision_id)
    snapshot = db.get(ApplicableSkillSnapshot, candidate.skill_snapshot_id)
    return EvaluationContext(
        student_id=student, workspace_id=workspace_id, sprint_number=slot.sprint_number, role_id=revision.role_id,
        skill_snapshot_id=candidate.skill_snapshot_id, locked_stack=workspace.locked_stack,
        applicable_skills=[
            {"id": entry.skill_id, "name": entry.name, "description": entry.description,
             "technology_id": entry.technology_id, "importance": entry.importance}
            for entry in snapshot.skills
        ],
        blueprint=Blueprint.model_validate(candidate.content), slot=FRAMEWORKS[revision.role_id].slots[slot.sequence - 1],
        slot_id=slot.id, task_id=spec.id, revision=spec.version, specification_version=spec.specification_version,
        task=GeneratedTask.model_validate(spec.content), dependencies=spec.dependency_snapshot, assigned_at=spec.assigned_at,
        started_at=spec.started_at, status=slot.status,
    )
