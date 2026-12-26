"""Internal progression contracts for authoritative future evaluations and sprint reviews."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InternshipProgressionEvent, InternshipSlot, InternshipSprint, InternshipTaskSpec, WorkplaceEvent
from app.schemas.internship_task import Difficulty, GeneratedTask
from app.services.baseline_lifecycle import fail
from app.services.internship_artifacts import AcceptedEvaluation, ArtifactEvidence, register_accepted
from app.services.internship_framework import DIFFICULTIES
from app.services.internship_tasks import current_slot
from app.services.internship_workspace import owned_workspace
from app.services.onboarding_access import lock_student


class EvaluationResult(BaseModel):
    """Trusted integration input from the service that persists canonical evaluation results."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evaluation_id: UUID
    submission_version_id: UUID
    task_id: UUID
    outcome: Literal["APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED"]
    criteria: dict[str, Literal["passed", "unmet"]]
    correctness_score: float | None = Field(default=None, ge=0, le=100)
    next_difficulty: Difficulty | None = None
    accepted_artifacts: tuple[ArtifactEvidence, ...] = ()


class FinalizedSprintReview(BaseModel):
    """Trusted integration input from the future sprint review service."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    review_id: UUID
    sprint_number: int = Field(ge=1, le=4)
    next_difficulty: Difficulty | None = None


def _event_exists(db: Session, workspace_id: UUID, kind: str, authority_id: UUID, details: dict) -> bool:
    prior = db.scalar(select(InternshipProgressionEvent).where(
        InternshipProgressionEvent.authority_id == authority_id, InternshipProgressionEvent.kind == kind,
    ))
    prior_details = dict(prior.details) if prior else {}
    if kind == "task_evaluation":
        prior_details.pop("artifact_version_ids", None)
    if prior and (prior.workspace_id != workspace_id or prior_details != details):
        fail(409, "CONFLICTING_PROGRESSION_RESULT")
    return prior is not None


def _set_next_slot(slot: InternshipSlot, difficulty: Difficulty | None, before: Difficulty) -> None:
    if slot.status != "locked" or difficulty is None:
        fail(409, "AUTHORITATIVE_DIFFICULTY_REQUIRED")
    if abs(DIFFICULTIES.index(difficulty) - DIFFICULTIES.index(before)) > 1:
        fail(409, "INVALID_DIFFICULTY_TRANSITION")
    slot.assigned_difficulty = difficulty
    slot.status = "eligible"


def apply_evaluation(db: Session, student: str, workspace_id: UUID, result: EvaluationResult) -> None:
    """Call internally with a persisted canonical evaluation. The caller owns commit."""
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    payload = result.model_dump(mode="json")
    # Preserve replay compatibility with historical progression events.
    for artifact in payload["accepted_artifacts"]:
        if artifact["reuse_version_id"] is None:
            artifact.pop("reuse_version_id")
    if _event_exists(db, workspace_id, "task_evaluation", result.evaluation_id, payload):
        return
    if workspace.status != "active":
        fail(409, "INTERNSHIP_PROGRESSION_BLOCKED")
    spec = db.get(InternshipTaskSpec, result.task_id)
    slot = db.get(InternshipSlot, spec.slot_id) if spec else None
    if not slot or slot.workspace_id != workspace.id or slot.status not in {
        "started", "awaiting_evaluation", "revision_required", "conditional_pass", "accepted",
    }:
        fail(409, "TASK_EVALUATION_BLOCKED")
    sprint = db.scalar(select(InternshipSprint).where(
        InternshipSprint.workspace_id == workspace.id, InternshipSprint.number == slot.sprint_number,
    ))
    current = current_slot(db, workspace)
    already_accepted = slot.status in {"accepted", "conditional_pass"}
    if sprint.status != "active" or (not already_accepted and (not current or current.id != slot.id)):
        fail(409, "TASK_EVALUATION_BLOCKED")
    task = GeneratedTask.model_validate(spec.content)
    latest_spec_id = db.scalar(select(InternshipTaskSpec.id).where(
        InternshipTaskSpec.slot_id == slot.id,
    ).order_by(InternshipTaskSpec.version.desc()).limit(1))
    if latest_spec_id != spec.id:
        fail(409, "TASK_SPECIFICATION_SUPERSEDED")
    if set(result.criteria) != {criterion.id for criterion in task.criteria}:
        fail(409, "EVALUATION_CRITERIA_MISMATCH")
    unmet_mandatory = any(
        result.criteria[criterion.id] == "unmet" and criterion.classification == "mandatory" for criterion in task.criteria
    )
    expected = (
        "CHANGES_REQUESTED" if unmet_mandatory else
        "CONDITIONALLY_APPROVED" if "unmet" in result.criteria.values() else "APPROVED"
    )
    if result.outcome != expected or (unmet_mandatory and result.accepted_artifacts):
        fail(409, "EVALUATION_OUTCOME_MISMATCH")
    if unmet_mandatory:
        if not already_accepted:
            slot.status = "revision_required"
    elif slot.status != "accepted":
        slot.status = "accepted" if result.outcome == "APPROVED" else "conditional_pass"
    if not unmet_mandatory and not already_accepted and slot.number < 5:
        next_slot = db.scalar(select(InternshipSlot).where(
            InternshipSlot.workspace_id == workspace.id, InternshipSlot.sequence == slot.sequence + 1,
        ))
        _set_next_slot(next_slot, result.next_difficulty, task.difficulty)
    if result.accepted_artifacts:
        version_ids = register_accepted(db, workspace_id, AcceptedEvaluation(
            result.evaluation_id, result.submission_version_id, spec.id, slot.id, result.accepted_artifacts,
        ), tuple(task.artifact_categories))
        payload["artifact_version_ids"] = [str(version_id) for version_id in version_ids]
    db.add(InternshipProgressionEvent(
        workspace_id=workspace_id, authority_id=result.evaluation_id, kind="task_evaluation", details=payload,
    ))
    db.flush()
    consider_sprint_review(db, workspace, sprint)


def workplace_review_events(db: Session, workspace_id: UUID, sprint_number: int) -> list[WorkplaceEvent]:
    return list(db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.sprint_number == sprint_number,
        WorkplaceEvent.status.in_(("delivered", "deferred")), WorkplaceEvent.mode != "informational",
    ).order_by(WorkplaceEvent.created_at, WorkplaceEvent.id)))


def workplace_review_blockers(db: Session, workspace_id: UUID, sprint_number: int) -> list[UUID]:
    return [event.id for event in workplace_review_events(db, workspace_id, sprint_number)]


def sprint_tasks_accepted(db: Session, workspace_id: UUID, sprint_number: int) -> bool:
    states = list(db.scalars(select(InternshipSlot.status).where(
        InternshipSlot.workspace_id == workspace_id, InternshipSlot.sprint_number == sprint_number,
    )))
    return states == ["accepted"] * 5


def consider_sprint_review(db: Session, workspace, sprint: InternshipSprint) -> None:
    if workspace.status != "active" or sprint.status != "active":
        return
    db.flush()
    if sprint_tasks_accepted(db, workspace.id, sprint.number) and not workplace_review_blockers(db, workspace.id, sprint.number):
        if db.scalar(select(WorkplaceEvent.id).where(
            WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.sprint_number == sprint.number,
            WorkplaceEvent.status == "pending",
        ).limit(1)):
            return
        from app.services.internship_workplace_events import close_schedule_window
        close_schedule_window(db, workspace.id, sprint.number)
        if sprint.number == 4:
            from app.services.internship_workplace_events import recovery_state
            if recovery_state(db, workspace, sprint)["required"]:
                return
        sprint.status = "review"
        workspace.status = "sprint_review"
        db.flush()


def reconcile_sprint_review(db: Session, workspace) -> None:
    """Recover an eligible active sprint under the existing student write lock."""
    if workspace.status != "active":
        return
    sprint = db.scalar(select(InternshipSprint).where(
        InternshipSprint.workspace_id == workspace.id, InternshipSprint.status == "active",
    ))
    if sprint:
        consider_sprint_review(db, workspace, sprint)


def apply_sprint_review(db: Session, student: str, workspace_id: UUID, result: FinalizedSprintReview) -> None:
    """Consume a finalized authoritative review. Final internship completion remains a Phase 6 decision."""
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    payload = result.model_dump(mode="json")
    if _event_exists(db, workspace_id, "sprint_review", result.review_id, payload):
        return
    sprints = list(db.scalars(select(InternshipSprint).where(
        InternshipSprint.workspace_id == workspace_id,
    ).order_by(InternshipSprint.number)))
    sprint = sprints[result.sprint_number - 1]
    if workspace.status != "sprint_review" or sprint.status != "review":
        fail(409, "SPRINT_REVIEW_NOT_READY")
    if workplace_review_blockers(db, workspace_id, sprint.number):
        fail(409, "WORKPLACE_RESPONSIBILITIES_PENDING")
    sprint.status = "completed"
    from app.services.internship_timing import events, record

    if any(row.kind == "internship_start" for row in events(db, workspace_id)):
        record(db, workspace_id, "sprint_end", sprint=sprint.number)
        if sprint.number < 4:
            record(db, workspace_id, "sprint_start", sprint=sprint.number + 1)
        else:
            record(db, workspace_id, "internship_end", action="reviewed")
    db.flush()
    if sprint.number < 4:
        previous = db.scalar(select(InternshipTaskSpec).join(
            InternshipSlot, InternshipTaskSpec.slot_id == InternshipSlot.id,
        ).where(
            InternshipSlot.workspace_id == workspace_id, InternshipSlot.sequence == sprint.number * 5,
        ).order_by(InternshipTaskSpec.version.desc()).limit(1))
        next_sprint = sprints[sprint.number]
        first = db.scalar(select(InternshipSlot).where(
            InternshipSlot.workspace_id == workspace_id, InternshipSlot.sprint_number == next_sprint.number,
            InternshipSlot.number == 1,
        ))
        _set_next_slot(first, result.next_difficulty, GeneratedTask.model_validate(previous.content).difficulty)
        next_sprint.status = "active"
        workspace.status = "active"
    db.add(InternshipProgressionEvent(
        workspace_id=workspace_id, authority_id=result.review_id, kind="sprint_review", details=payload,
    ))
    db.flush()
