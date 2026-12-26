"""Trusted workplace timing inputs and the Phase 5 evidence projection."""

import hashlib
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    InternshipEvaluation, InternshipProgressionEvent, InternshipSlot, InternshipSubmission,
    WorkplaceEvent, WorkplaceEvidence, WorkplaceMessage, WorkplaceResponse,
)
from app.services.baseline_lifecycle import fail, now
from app.services.internship_progression import consider_sprint_review, workplace_review_blockers
from app.services.internship_workplace_events import active_sprint, event_view, owned_event
from app.services.internship_workspace import owned_workspace
from app.services.onboarding_access import lock_student

DIMENSIONS = ("adaptability", "communication", "collaboration", "professional_judgment", "time_management")


def record_repeated_unrelated(db: Session, workspace_id: UUID, sprint_number: int, task_id: UUID, evaluation_id: UUID):
    prior = db.scalar(select(func.count()).select_from(InternshipEvaluation).join(InternshipSubmission).where(
        InternshipSubmission.task_id == task_id, InternshipEvaluation.id != evaluation_id,
        InternshipEvaluation.outcome == "UNRELATED",
    ))
    if prior:
        from app.services.internship_workplace_behaviour import VERSION, prospective
        behaviour = None
        if prospective(db, workspace_id):
            behaviour = {"version": VERSION, "opportunity_id": str(task_id), "source_id": str(evaluation_id),
                         "dimension": "professional_judgment", "actor": "student", "basis": "demonstrated",
                         "quality": "substantive", "polarity": "negative", "impact": "material",
                         "corroborated": True, "sprint": sprint_number,
                         "behaviour": "Repeated unrelated submission after feedback.", "source_type": "evaluation_outcome"}
        db.add(WorkplaceEvidence(
            workspace_id=workspace_id, sprint_number=sprint_number, source_id=evaluation_id,
            source_type="unrelated_submission", dimension="professional_judgment",
            observation="Another unrelated submission was recorded after feedback was made available for the prior submission.",
            behaviour=behaviour,
        ))


def record_active_time(db: Session, student: str, workspace_id: UUID, event_id: UUID, active_seconds: int):
    """Phase 7 supplies cumulative actionable time, excluding pauses and blocking system delays."""
    lock_student(db, student, require_active_student=True)
    owned_workspace(db, student, workspace_id)
    event = owned_event(db, workspace_id, event_id)
    if event.status != "delivered" or not event.delivered_at or active_seconds < (event.active_seconds or 0):
        fail(409, "INVALID_WORKPLACE_TIMING_OBSERVATION")
    event.active_seconds = active_seconds


def record_manager_enquiry(db: Session, student: str, workspace_id: UUID, *, overrun_task_id: UUID | None = None):
    """Internal only. Overruns must come from the authoritative Phase 7 time policy."""
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    sprint = active_sprint(db, workspace_id)
    if workspace.status != "active" or not sprint:
        fail(409, "WORKPLACE_ENQUIRY_BLOCKED")
    overdue = list(db.scalars(select(WorkplaceEvent.id).where(
        WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.sprint_number == sprint.number,
        WorkplaceEvent.status == "delivered", WorkplaceEvent.active_seconds > 86400,
        (WorkplaceEvent.category == "light") | (WorkplaceEvent.acknowledged_at.is_(None)),
        WorkplaceEvent.category != "reactive",
    ).order_by(WorkplaceEvent.id)))
    if overrun_task_id:
        from app.services.internship_tasks import evaluation_context

        context = evaluation_context(db, student, workspace_id, overrun_task_id)
        if context.status != "started":
            fail(409, "WORKPLACE_ENQUIRY_CONTEXT_CHANGED")
    issues = [str(item) for item in overdue] + ([str(overrun_task_id)] if overrun_task_id else [])
    if not issues:
        return None
    signature = "reactive:" + hashlib.sha256(",".join(issues).encode()).hexdigest()
    related = db.scalar(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.sprint_number == sprint.number,
        WorkplaceEvent.category == "reactive",
        ((WorkplaceEvent.status == "delivered") | (WorkplaceEvent.schedule_key == signature)),
    ).limit(1))
    if related:
        return related
    row = WorkplaceEvent(
        workspace_id=workspace_id, sprint_number=sprint.number, category="reactive", schedule_key=signature,
        status="delivered", mode="written", delivered_at=now(), operations=[],
        specification={
            "event_type": "manager_progress_enquiry", "agent_id": "manager", "mode": "written",
            "description": "The manager requests an update on a responsibility that needs attention.",
            "justification": "The authoritative timing record identifies an unresolved or overdue responsibility.",
            "references": issues, "action": "Explain the current status, any blockers and your recovery plan.",
            "effort_hours": 0.25, "acknowledgement_hours": 24, "resolution_policy": "before_sprint_review", "change": None,
        },
        verification={"verdict": "APPROVED", "method": "authoritative_timing"},
    )
    db.add(row)
    db.flush()
    return row


def cancel_event(db: Session, student: str, workspace_id: UUID, event_id: UUID, reason: str):
    """Called only by authorized future lifecycle or event-correction services."""
    if reason not in {"system_error", "ai_infeasible", "artifact_incompatible", "workspace_discontinued"}:
        fail(422, "INVALID_WORKPLACE_CANCELLATION")
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    event = owned_event(db, workspace_id, event_id)
    if event.status in {"resolved", "skipped", "cancelled"}:
        return
    event.status, event.failure_code = "cancelled", reason
    event.lease_until = event.lease_token = None
    event.operations = [*event.operations, {"status": "cancelled", "reason": reason, "at": now().isoformat()}]
    sprint = active_sprint(db, workspace_id)
    if sprint:
        consider_sprint_review(db, workspace, sprint)


def workplace_handoff(db: Session, student: str, workspace_id: UUID, sprint_number: int) -> dict:
    """Internal Phase 5 contract. Observations and provenance are retained without scores."""
    owned_workspace(db, student, workspace_id)
    events = list(db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.sprint_number == sprint_number,
    ).order_by(WorkplaceEvent.created_at, WorkplaceEvent.id)))
    history = []
    for event in events:
        responses = list(db.scalars(select(WorkplaceResponse).where(
            WorkplaceResponse.event_id == event.id,
        ).order_by(WorkplaceResponse.version)))
        history.append(event_view(event) | {
            "verification": event.verification,
            "responses": [{"id": row.id, "version": row.version, "status": row.status, "evaluation": row.evaluation,
                           "manifest": row.manifest, "evidence": row.evidence} for row in responses],
        })
    observations = list(db.scalars(select(WorkplaceEvidence).where(
        WorkplaceEvidence.workspace_id == workspace_id, WorkplaceEvidence.sprint_number == sprint_number,
    ).order_by(WorkplaceEvidence.created_at, WorkplaceEvidence.id)))
    exclusions = {event.id: event.failure_code or event.status for event in events if event.status in {"cancelled", "skipped", "failed"} or not event.delivered_at}
    response_to_event = {row["id"]: event["id"] for event in history for row in event["responses"]}
    corrected_tasks = db.scalars(select(InternshipProgressionEvent.details["task_id"].astext).where(
        InternshipProgressionEvent.workspace_id == workspace_id, InternshipProgressionEvent.kind == "task_correction",
    )).all()
    evidence_ids = {row.source_id for row in observations if row.source_type == "unrelated_submission"}
    if evidence_ids and corrected_tasks:
        excluded_ids = db.scalars(select(InternshipEvaluation.id).join(InternshipSubmission).where(
            InternshipEvaluation.id.in_(evidence_ids), InternshipSubmission.task_id.in_([UUID(value) for value in corrected_tasks]),
        ))
        exclusions.update({item: "task_specification_superseded" for item in excluded_ids})
    projected = [
        {"dimension": row.dimension, "source_id": row.source_id, "source_type": row.source_type,
         "observation": row.observation, "exclusion_reason": row.exclusion_reason
         or exclusions.get(response_to_event.get(row.source_id, row.source_id)),
         **({"behaviour": row.behaviour} if row.behaviour else {})}
        for row in observations
    ]
    chats = db.scalars(select(WorkplaceMessage).join(InternshipSlot, InternshipSlot.id == WorkplaceMessage.slot_id).where(
        WorkplaceMessage.workspace_id == workspace_id, InternshipSlot.sprint_number == sprint_number,
        WorkplaceMessage.status == "completed", WorkplaceMessage.refused.is_(False),
    ).order_by(WorkplaceMessage.created_at, WorkplaceMessage.id))
    return {
        "workspace_id": workspace_id, "sprint_number": sprint_number, "events": history,
        "responsibilities_pending": workplace_review_blockers(db, workspace_id, sprint_number),
        "observations": projected,
        "coverage": {key: any(row["dimension"] == key and not row["exclusion_reason"] for row in projected) for key in DIMENSIONS},
        "conversation_context": [{"id": row.id, "slot_id": row.slot_id, "agent": row.agent_id,
                                  "message": row.message, "reply": row.reply} for row in chats],
    }
