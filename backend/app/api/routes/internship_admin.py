"""Narrow administrator controls and metadata-only operational monitoring."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, require_role
from app.models import (
    AssessmentAttempt, InternshipAdminAction, InternshipAIRequest, InternshipBlueprint, InternshipDefence,
    InternshipEvaluation, InternshipFinal,
    InternshipSlot, InternshipSprint, InternshipSubmission, InternshipTaskSpec, InternshipWorkspace,
    StudentSuspension, TechnicalProfileRevision, User, WorkplaceEvent, WorkplaceResponse,
)
from app.services import internship_defence, internship_final, internship_submissions, internship_timing, internship_workplace_responses
from app.services.baseline_lifecycle import fail, now
from app.services.internship_tasks import TaskCorrectionAuthorization, generate_current
from app.services.onboarding_access import lock_student
from app.services.admin_service import versioned_summary

router = APIRouter(prefix="/api/admin/internships-v2", tags=["Internship administration"])
Admin = Depends(require_role("admin", "administrator"))


class Intervention(BaseModel):
    action: Literal["suspend", "restore", "recover_final", "recover_task_evaluation",
                    "recover_workplace_response", "recover_sprint_assessment", "reconcile_timing",
                    "escalate_issue", "correct_task"]
    reason: str = Field(min_length=3, max_length=1000)
    target_id: UUID | None = None
    request_id: UUID | None = None


def audit(db, actor, workspace, action, reason, outcome):
    db.add(InternshipAdminAction(actor=actor.student_id, target=str(workspace.id), action=action,
                                 reason=reason, occurred_at=now(), outcome=outcome))


@router.get("")
def listing(
    q: str = Query("", max_length=100), status: str | None = Query(None, max_length=20),
    student_id: str | None = Query(None, max_length=100),
    offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db), actor: CurrentUser = Admin,
):
    query = select(InternshipWorkspace, User.full_name).join(User, User.student_id == InternshipWorkspace.student_id)
    if student_id is not None:
        query = query.where(InternshipWorkspace.student_id == student_id)
    if q:
        query = query.where(or_(User.full_name.icontains(q, autoescape=True),
                                User.student_id == q, User.email.icontains(q, autoescape=True)))
    if status == "overdue":
        query = query.where(InternshipWorkspace.status.in_(("active", "paused", "sprint_review")))
    elif status:
        query = query.where(InternshipWorkspace.status == status)
    query = query.order_by(InternshipWorkspace.started_at.desc(), InternshipWorkspace.id)
    if status != "overdue":
        query = query.offset(offset).limit(limit)
    rows = db.execute(query)
    items = []
    for workspace, name in rows:
        timing = internship_timing.timing_view(db, workspace)
        overdue = any(row["overdue"] for row in timing["sprints"])
        if status == "overdue":
            if not overdue:
                continue
            if offset:
                offset -= 1
                continue
        blueprint = db.get(InternshipBlueprint, workspace.blueprint_id)
        profile = db.get(TechnicalProfileRevision, blueprint.profile_revision_id)
        baseline = db.get(AssessmentAttempt, workspace.baseline_attempt_id)
        final = db.scalar(select(InternshipFinal).where(InternshipFinal.workspace_id == workspace.id))
        sprints = list(db.execute(select(InternshipSprint.number, InternshipSprint.status)
                                  .where(InternshipSprint.workspace_id == workspace.id)
                                  .order_by(InternshipSprint.number)).mappings())
        tasks = dict(db.execute(select(InternshipSlot.status, func.count()).where(
            InternshipSlot.workspace_id == workspace.id).group_by(InternshipSlot.status)).all())
        suspension = db.get(StudentSuspension, workspace.student_id)
        items.append({"id": workspace.id, "student": name, "student_id": workspace.student_id, "status": workspace.status,
                      "suspended": bool(suspension and suspension.restored_at is None), "sprints": sprints,
                      "task_counts": tasks, "overdue": overdue, "title": blueprint.content["title"], "started_at": workspace.started_at, "role": profile.role_label, "domain": profile.domain_label,
                      "baseline": baseline.weighted_percentage,
                      "final_status": final.status if final else None, "coverage_blockers": final.blockers if final else [],
                      "final_failure": final.failure_code if final else None,
                      "can_recover_final": bool(final and (final.status == "failed" or
                          (final.status == "pending" and final.lease_until and final.lease_until <= now()))),
                      "report_available": bool(final and final.status == "completed" and final.pdf),
                      "recoverable": recoverable(db, workspace.id)})
        if len(items) == limit:
            break
    counts = dict(db.execute(select(InternshipWorkspace.status, func.count()).group_by(InternshipWorkspace.status)).all())
    requests = db.execute(select(InternshipAIRequest.operation, func.count().label("requests"),
                                 func.avg(InternshipAIRequest.latency_ms).label("average_ms"),
                                 func.count(InternshipAIRequest.usage["totalTokenCount"].as_integer()).label("token_reported"),
                                 func.count().filter(
                                     InternshipAIRequest.http_status.is_(None),
                                     InternshipAIRequest.usage["diagnostic"]["provider_category"].as_string()
                                     .in_(("provider_network_error", "provider_timeout")),
                                 ).label("transport_failures"),
                                 func.count().filter(InternshipAIRequest.outcome == "provider_failure",
                                                     InternshipAIRequest.http_status.is_(None)).label("no_http_response"),
                                 func.sum(InternshipAIRequest.usage["totalTokenCount"].as_integer()).label("tokens"),
                                 func.count().filter(InternshipAIRequest.attempt > 1).label("retries"),
                                 func.count(func.distinct(InternshipAIRequest.operation_id))
                                 .filter(InternshipAIRequest.published_at.is_not(None)).label("published_operations"),
                                 func.count().filter(InternshipAIRequest.outcome != "validated").label("unvalidated"))
                          .group_by(InternshipAIRequest.operation)).mappings().all()
    outcomes = db.execute(select(
        InternshipAIRequest.operation, InternshipAIRequest.outcome, func.count().label("count"),
    ).group_by(InternshipAIRequest.operation, InternshipAIRequest.outcome)
      .order_by(InternshipAIRequest.operation, InternshipAIRequest.outcome)).mappings().all()
    history = list(db.scalars(select(InternshipAdminAction).order_by(InternshipAdminAction.occurred_at.desc()).limit(25)))
    return {"items": items, "counts": counts, "operations": requests, "outcomes": list(map(dict, outcomes)), "audit": [
        {key: getattr(row, key) for key in ("id", "actor", "target", "action", "reason", "occurred_at", "outcome")}
        for row in history]}



@router.get("/{workspace_id}/records")
def records(workspace_id: UUID, db: Session = Depends(get_db), actor: CurrentUser = Admin):
    """Return saved assessment summaries for one workspace without student workflow reconciliation."""
    workspace = db.get(InternshipWorkspace, workspace_id)
    if workspace is None:
        fail(404, "WORKSPACE_NOT_FOUND")
    submissions = db.execute(select(
        InternshipSubmission.id, InternshipSubmission.version, InternshipSubmission.format,
        InternshipSubmission.created_at, InternshipTaskSpec.content["title"].astext.label("task"),
        InternshipEvaluation.status, InternshipEvaluation.outcome,
        InternshipEvaluation.result["score"].label("score"),
    ).join(InternshipTaskSpec, InternshipSubmission.task_id == InternshipTaskSpec.id)
      .join(InternshipSlot, InternshipTaskSpec.slot_id == InternshipSlot.id)
      .outerjoin(InternshipEvaluation, InternshipEvaluation.submission_id == InternshipSubmission.id)
      .where(InternshipSlot.workspace_id == workspace_id)
      .order_by(InternshipSubmission.created_at.desc(), InternshipSubmission.id)).mappings().all()
    workplace = db.execute(select(
        WorkplaceEvent.id, WorkplaceEvent.sprint_number, WorkplaceEvent.status, WorkplaceEvent.failure_code,
        WorkplaceEvent.mode, WorkplaceEvent.delivered_at, WorkplaceEvent.acknowledged_at, WorkplaceEvent.resolved_at,
        WorkplaceEvent.specification["description"].astext.label("description"),
    ).where(WorkplaceEvent.workspace_id == workspace_id)
      .order_by(WorkplaceEvent.sprint_number, WorkplaceEvent.created_at, WorkplaceEvent.id)).mappings().all()
    reviews = db.execute(select(
        InternshipDefence.id, InternshipDefence.sprint_number, InternshipDefence.status,
        InternshipDefence.assessment["review_performance"].label("score"),
        InternshipDefence.assessment["defence_scoring"].label("defence_scoring"),
        InternshipDefence.assessment["sprint_competencies"].label("competencies"),
        InternshipDefence.assessment["satisfaction"]["category"].astext.label("satisfaction"),
    ).where(InternshipDefence.workspace_id == workspace_id)
      .order_by(InternshipDefence.sprint_number)).mappings().all()
    reports = db.execute(select(
        InternshipFinal.id, InternshipFinal.version, InternshipFinal.status, InternshipFinal.generated_at,
        InternshipFinal.completed_at, InternshipFinal.failure_code,
        InternshipFinal.pdf.is_not(None).label("report_available"),
    ).where(InternshipFinal.workspace_id == workspace_id)).mappings().all()
    summary = versioned_summary(db, workspace)
    return {"submissions": list(map(dict, submissions)), "workplace": list(map(dict, workplace)),
            "reviews": list(map(dict, reviews)), "reports": list(map(dict, reports)),
            "competency_labels": summary["competency_labels"], "competencies": summary["competencies"],
            "satisfaction": summary["satisfaction"]}


def recoverable(db, workspace_id):
    current = now()
    submissions = db.execute(select(InternshipEvaluation, InternshipSubmission.id).join(InternshipSubmission)
                             .join(InternshipTaskSpec).join(InternshipSlot).where(
                                 InternshipSlot.workspace_id == workspace_id,
                                 or_(InternshipEvaluation.status == "failed",
                                     InternshipEvaluation.lease_until <= current)).limit(20)).all()
    defences = db.scalars(select(InternshipDefence).where(
        InternshipDefence.workspace_id == workspace_id,
        or_(InternshipDefence.status == "evaluation_failed",
            (InternshipDefence.status == "evaluating") & (InternshipDefence.lease_until <= current))).limit(20)).all()
    responses = db.scalars(select(WorkplaceResponse).join(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.status == "delivered",
        or_(WorkplaceResponse.status == "failed", WorkplaceResponse.lease_until <= current)).limit(20)).all()
    return [
        {"id": sid, "action": "recover_task_evaluation", "failure": row.failure_code}
        for row, sid in submissions if row.failure_code != "publication_deferred"
    ] + [
        {"id": row.id, "action": "recover_sprint_assessment", "failure": row.failure_code}
        for row in defences if row.failure_code != "publication_deferred"
    ] + [
        {"id": row.id, "action": "recover_workplace_response", "failure": row.failure_code} for row in responses
    ]


@router.post("/{workspace_id}/actions")
async def intervene(workspace_id: UUID, payload: Intervention, db: Session = Depends(get_db),
                    actor: CurrentUser = Admin):
    reason = payload.reason.strip()
    if len(reason) < 3:
        fail(422, "ADMIN_REASON_REQUIRED")
    workspace = db.get(InternshipWorkspace, workspace_id)
    if workspace is None:
        fail(404, "INTERNSHIP_NOT_FOUND")
    student = workspace.student_id
    lock_student(db, student, require_active_student=True, allow_suspended=True)
    if payload.action == "reconcile_timing":
        events = db.scalars(select(WorkplaceEvent).where(
            WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.status == "delivered",
        )).all()
        before = {event.id: event.active_seconds for event in events}
        internship_timing.reconcile_workplace(db, workspace)
        changes = [{"event_id": event.id, "before": before[event.id], "after": event.active_seconds}
                   for event in events if before[event.id] != event.active_seconds]
        audit(db, actor, workspace, payload.action, reason, "recomputed")
        db.commit()
        return {"outcome": "recomputed", "timing_changes": changes}
    if payload.action in {"escalate_issue", "correct_task"}:
        target = payload.target_id
        task = db.scalar(select(InternshipTaskSpec.id).join(InternshipSlot).where(
            InternshipTaskSpec.id == target, InternshipSlot.workspace_id == workspace_id))
        event = db.scalar(select(WorkplaceEvent.id).where(
            WorkplaceEvent.id == target, WorkplaceEvent.workspace_id == workspace_id))
        defence = db.scalar(select(InternshipDefence.id).where(
            InternshipDefence.id == target, InternshipDefence.workspace_id == workspace_id))
        if target is None or not (task or event or defence):
            fail(404, "ISSUE_TARGET_NOT_FOUND")
        if payload.action == "correct_task":
            if not task or not payload.request_id:
                fail(422, "TASK_CORRECTION_AUTHORIZATION_REQUIRED")
            authorization = TaskCorrectionAuthorization(
                authorization_id=payload.request_id, task_id=task, issue=reason,
            )
            audit(db, actor, workspace, payload.action, reason, "requested")
            db.commit()
            result = await generate_current(db, student, workspace_id, authorization=authorization)
            outcome = result.status if result else "not_available"
            audit(db, actor, workspace, payload.action, reason, outcome)
            db.commit()
            return {"outcome": outcome}
        audit(db, actor, workspace, payload.action, reason, str(target))
        db.commit()
        return {"outcome": "recorded"}
    if payload.action in {"recover_task_evaluation", "recover_sprint_assessment", "recover_workplace_response"}:
        if not any(row["id"] == payload.target_id and row["action"] == payload.action
                   for row in recoverable(db, workspace_id)):
            fail(409, "FAILED_OPERATION_REQUIRED")
        target_id = payload.target_id
        audit(db, actor, workspace, payload.action, reason, "requested")
        db.commit()
        if payload.action == "recover_task_evaluation":
            task_id = db.get(InternshipSubmission, target_id).task_id
            result = await internship_submissions.run_evaluation(db, student, workspace_id, task_id, target_id, retry=True)
        elif payload.action == "recover_sprint_assessment":
            number = db.get(InternshipDefence, target_id).sprint_number
            result = await internship_defence.evaluate(db, student, workspace_id, number)
        else:
            event_id = db.get(WorkplaceResponse, target_id).event_id
            result = await internship_workplace_responses.evaluate_response(
                db, student, workspace_id, event_id, target_id, retry=True)
        outcome = result["status"] if isinstance(result, dict) else result.status
        audit(db, actor, workspace, payload.action, reason, outcome)
        db.commit()
        return {"outcome": outcome}
    if payload.action == "recover_final":
        final = db.scalar(select(InternshipFinal).where(InternshipFinal.workspace_id == workspace_id))
        if not final or not (final.status == "failed" or (final.status == "pending" and final.lease_until <= now())):
            fail(409, "FAILED_OPERATION_REQUIRED")
        audit(db, actor, workspace, payload.action, reason, "requested")
        db.commit()
        result = await internship_final.generate(db, student, workspace_id)
        audit(db, actor, workspace, payload.action, reason, result["status"])
        db.commit()
        return {"outcome": result["status"]}

    suspension = db.get(StudentSuspension, student)
    active = db.scalar(select(InternshipWorkspace).where(
        InternshipWorkspace.student_id == student, InternshipWorkspace.status.in_(("active", "sprint_review", "paused"))))
    at = now()
    if payload.action == "suspend":
        if suspension and suspension.restored_at is None:
            fail(409, "ACCOUNT_ALREADY_SUSPENDED")
        if not suspension:
            suspension = StudentSuspension(student_id=student, suspended_at=at)
            db.add(suspension)
        suspension.suspended_at, suspension.restored_at = at, None
        if active:
            internship_timing.record(db, active.id, "suspension_start", at=at, previous=active.status)
            active.status = "paused"
    else:
        if not suspension or suspension.restored_at is not None:
            fail(409, "ACCOUNT_NOT_SUSPENDED")
        suspension.restored_at = at
        if active:
            history = internship_timing.events(db, active.id)
            prior = next(row.details["previous"] for row in reversed(history) if row.kind == "suspension_start")
            active.status = prior
            internship_timing.record(db, active.id, "suspension_end", at=at)
            if prior == "active":
                from app.services.internship_submissions import publish_deferred
                publish_deferred(db, student, active.id)
            elif prior == "sprint_review":
                from app.services.internship_defence import publish_deferred_review
                publish_deferred_review(db, student, active)
    audit(db, actor, workspace, payload.action, reason, "applied")
    db.commit()
    return {"outcome": "applied"}
