"""Atomically confirm a verified project and read its locked workspace."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InternshipBlueprint, InternshipProgressionEvent, InternshipSlot, InternshipSprint, InternshipTaskSpec, InternshipWorkspace
from app.models.internship_workspace import IN_PROGRESS_WORKSPACE_STATES
from app.schemas.internship_blueprint import Blueprint
from app.schemas.technology_stacks import NormalizedTechnology
from app.services.baseline_handoff import require_internship_eligibility
from app.services.baseline_lifecycle import fail, now
from app.services.internship_blueprint import generic_project_title
from app.services.internship_blueprint_lifecycle import assert_current, owned_candidate, round_consumed
from app.services.internship_framework import FRAMEWORKS, SPRINT_DAYS, SPRINT_NAMES
from app.services.onboarding_access import lock_student


WorkspaceStatus = Literal["active", "paused", "sprint_review", "completed", "discontinued"]


class WorkspaceSummary(BaseModel):
    id: UUID
    blueprint_id: UUID
    title: str
    status: WorkspaceStatus
    started_at: datetime


class SlotView(BaseModel):
    id: UUID
    framework_slot_id: str
    sequence: int
    status: str
    objective: str
    pending_improvements: list[str]


class SprintWorkplaceAction(BaseModel):
    id: UUID
    mode: str | None
    status: str
    action: str | None
    description: str | None
    acknowledged: bool


class SprintView(BaseModel):
    number: int
    name: str
    milestone: str
    status: Literal["locked", "active", "review", "completed"]
    planned_days: int
    slots: list[SlotView]
    accepted_tasks: int
    review_ready: bool
    outstanding_workplace_actions: list[SprintWorkplaceAction]
    workplace_recovery_required: bool = False


class LockedTechnology(NormalizedTechnology):
    technology_label: str | None = None


class WorkspaceView(WorkspaceSummary):
    blueprint: Blueprint
    profile_revision_id: UUID
    confirmed_stack_id: UUID
    skill_snapshot_id: UUID
    baseline_attempt_id: UUID
    framework_version: str
    blueprint_version: str
    initial_difficulty: Literal["BEGINNER", "INTERMEDIATE", "ADVANCED"]
    locked_stack: list[LockedTechnology]
    sprints: list[SprintView]


def _summary(row: InternshipWorkspace, title: str) -> dict:
    return {
        "id": row.id, "blueprint_id": row.blueprint_id, "title": title,
        "status": row.status, "started_at": row.started_at.astimezone(timezone.utc),
    }


def workspace_view(db: Session, row: InternshipWorkspace) -> WorkspaceView:
    from app.services.internship_progression import workplace_review_events

    candidate = owned_candidate(db, row.student_id, row.blueprint_id)
    blueprint = Blueprint.model_validate(candidate.content)
    sprints = db.scalars(select(InternshipSprint).where(
        InternshipSprint.workspace_id == row.id,
    ).order_by(InternshipSprint.number))
    slots = list(db.scalars(select(InternshipSlot).where(
        InternshipSlot.workspace_id == row.id,
    ).order_by(InternshipSlot.sequence)))
    deferred_slots = {slot.id for slot in slots if slot.status == "conditional_pass"}
    pending_improvements = {}
    if deferred_slots:
        specs = {
            str(spec.id): spec for spec in db.scalars(select(InternshipTaskSpec).where(InternshipTaskSpec.slot_id.in_(deferred_slots)))
        }
        evaluations = db.scalars(select(InternshipProgressionEvent).where(
            InternshipProgressionEvent.workspace_id == row.id, InternshipProgressionEvent.kind == "task_evaluation",
            InternshipProgressionEvent.details["outcome"].astext == "CONDITIONALLY_APPROVED",
        ).order_by(InternshipProgressionEvent.created_at, InternshipProgressionEvent.id))
        for event in evaluations:
            spec = specs.get(event.details["task_id"])
            if spec:
                pending_improvements[spec.slot_id] = [
                    criterion["description"] for criterion in spec.content["criteria"]
                    if criterion["classification"] == "improvement" and event.details["criteria"][criterion["id"]] == "unmet"
                ]
    from app.services.internship_workplace_events import recovery_state

    return WorkspaceView(
        **_summary(row, blueprint.title), blueprint=blueprint,
        profile_revision_id=candidate.profile_revision_id, confirmed_stack_id=candidate.confirmed_stack_id,
        skill_snapshot_id=candidate.skill_snapshot_id, baseline_attempt_id=candidate.baseline_attempt_id,
        framework_version=candidate.framework_version, blueprint_version=candidate.blueprint_version,
        initial_difficulty=row.initial_difficulty, locked_stack=row.locked_stack,
        sprints=[
            SprintView(
                number=sprint.number, name=SPRINT_NAMES[sprint.number - 1],
                milestone=blueprint.milestones[sprint.number - 1].description,
                status=sprint.status, planned_days=SPRINT_DAYS,
                accepted_tasks=sum(slot.sprint_number == sprint.number and slot.status == "accepted" for slot in slots),
                review_ready=row.status == "sprint_review" and sprint.status == "review",
                workplace_recovery_required=(sprint.status == "active" and sprint.number == 4
                    and recovery_state(db, row, sprint)["required"]),
                outstanding_workplace_actions=[
                    SprintWorkplaceAction(
                        id=event.id, mode=event.mode, status=event.status, acknowledged=event.acknowledged_at is not None,
                        action=(event.specification or {}).get("action") if event.delivered_at else None,
                        description=(event.specification or {}).get("description") if event.delivered_at else None,
                    ) for event in workplace_review_events(db, row.id, sprint.number)
                ] if sprint.status == "active" else [],
                slots=[
                    SlotView(id=slot.id, framework_slot_id=slot.framework_slot_id, sequence=slot.sequence,
                             status=slot.status, objective=slot.coverage["objective"],
                             pending_improvements=pending_improvements.get(slot.id, []))
                    for slot in slots if slot.sprint_number == sprint.number
                ],
            ) for sprint in sprints
        ],
    )


def owned_workspace(db: Session, student: str, workspace_id: UUID) -> InternshipWorkspace:
    row = db.scalar(select(InternshipWorkspace).where(
        InternshipWorkspace.student_id == student, InternshipWorkspace.id == workspace_id,
    ))
    if row is None:
        fail(404, "INTERNSHIP_NOT_FOUND")
    return row


def current_workspace(db: Session, student: str) -> WorkspaceView | None:
    from app.services.internship_progression import reconcile_sprint_review

    lock_student(db, student, require_active_student=True)
    row = db.scalar(select(InternshipWorkspace).where(
        InternshipWorkspace.student_id == student, InternshipWorkspace.status.in_(IN_PROGRESS_WORKSPACE_STATES),
    ))
    if row:
        reconcile_sprint_review(db, row)
    response = workspace_view(db, row) if row else None
    db.commit()
    return response


def reconciled_workspace(db: Session, student: str, workspace_id: UUID) -> InternshipWorkspace:
    """Read current owner state and reconcile eligible sprint progression before returning."""
    from app.services.internship_progression import reconcile_sprint_review

    lock_student(db, student, require_active_student=True)
    row = owned_workspace(db, student, workspace_id)
    reconcile_sprint_review(db, row)
    return row


def history(db: Session, student: str, limit: int, offset: int) -> list[WorkspaceSummary]:
    query = select(InternshipWorkspace, InternshipBlueprint.content["title"].astext).join(
        InternshipBlueprint, InternshipWorkspace.blueprint_id == InternshipBlueprint.id,
    ).where(InternshipWorkspace.student_id == student).order_by(
        InternshipWorkspace.started_at.desc(), InternshipWorkspace.id.desc(),
    ).limit(limit).offset(offset)
    return [WorkspaceSummary(**_summary(row, title)) for row, title in db.execute(query)]


def confirm(db: Session, student: str, candidate_id: UUID) -> WorkspaceView:
    lock_student(db, student, require_active_student=True)
    candidate = owned_candidate(db, student, candidate_id)
    existing = db.scalar(select(InternshipWorkspace).where(InternshipWorkspace.blueprint_id == candidate_id))
    if existing:
        response = workspace_view(db, existing)
        db.commit()
        return response
    try:
        handoff = require_internship_eligibility(db, student)
    except HTTPException as exc:
        if exc.detail == {"code": "CURRENT_BASELINE_REQUIRED"}:
            fail(409, "STALE_BLUEPRINT")
        raise
    assert_current(db, candidate, handoff)
    if candidate.status != "verified":
        fail(409, "VERIFIED_BLUEPRINT_REQUIRED")
    if round_consumed(db, candidate):
        fail(409, "BLUEPRINT_ALREADY_USED")
    blueprint = Blueprint.model_validate(candidate.content)
    if generic_project_title(blueprint.title):
        fail(409, "BLUEPRINT_PROJECT_DEFINITION_REQUIRED")
    framework = FRAMEWORKS[handoff.profile.revision.role_id]
    row = InternshipWorkspace(
        student_id=student, blueprint_id=candidate.id, baseline_attempt_id=candidate.baseline_attempt_id,
        locked_stack=handoff.confirmed_technologies, initial_difficulty=handoff.result.score.initial_difficulty,
        status="active", started_at=now(),
    )
    db.add(row)
    db.flush()
    from app.services.internship_timing import record

    record(db, row.id, "internship_start", at=row.started_at)
    record(db, row.id, "sprint_start", at=row.started_at, sprint=1)
    db.add_all(InternshipSprint(
        workspace_id=row.id, number=sprint.number, status="active" if sprint.number == 1 else "locked",
    ) for sprint in framework.sprints)
    db.flush()
    db.add_all(InternshipSlot(
        workspace_id=row.id, sprint_number=slot.sprint_number, number=slot.slot_number,
        sequence=slot.sequence, framework_slot_id=slot.id,
        status="eligible" if slot.sequence == 1 else "locked",
        coverage={
            "objective": slot.objective,
            "skills": dict.fromkeys(plan.skill_ids, "opportunity_assigned"),
            "competencies": dict.fromkeys(plan.competency_ids, "opportunity_assigned"),
        },
    ) for slot, plan in zip(framework.slots, blueprint.slots, strict=True))
    db.flush()
    from app.services.internship_workplace_events import reserve_schedule
    reserve_schedule(db, row)
    response = workspace_view(db, row)
    db.commit()
    return response
