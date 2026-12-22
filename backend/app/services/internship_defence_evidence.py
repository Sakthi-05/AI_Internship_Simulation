"""Freeze the authoritative evidence for a single review-ready sprint."""

from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    ApplicableSkillSnapshot, InternshipArtifact, InternshipArtifactVersion, InternshipBlueprint,
    InternshipEvaluation, InternshipSlot, InternshipSubmission, InternshipTaskSpec, WorkplaceEvent, WorkplaceResponse,
)
from app.services.baseline_lifecycle import fail
from app.services.internship_artifacts import associated_version_ids
from app.services.internship_progression import workplace_review_blockers
from app.services.internship_workplace_handoff import DIMENSIONS, workplace_handoff


def freeze_evidence(db: Session, student: str, workspace, sprint_number: int) -> dict:
    if workplace_review_blockers(db, workspace.id, sprint_number):
        fail(409, "WORKPLACE_RESPONSIBILITIES_PENDING")
    if db.scalar(select(WorkplaceResponse.id).join(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.sprint_number == sprint_number,
        WorkplaceEvent.status.not_in(("cancelled", "skipped")), WorkplaceResponse.status.in_(("submitted", "pending")),
    ).limit(1)):
        fail(409, "SPRINT_EVALUATION_PENDING")
    slots = list(db.scalars(select(InternshipSlot).where(
        InternshipSlot.workspace_id == workspace.id, InternshipSlot.sprint_number == sprint_number,
    ).order_by(InternshipSlot.number)))
    if len(slots) != 5 or any(slot.status != "accepted" for slot in slots):
        fail(409, "SPRINT_CORE_TASKS_PENDING")
    tasks = []
    sources = {}
    blueprint = db.get(InternshipBlueprint, workspace.blueprint_id)
    skills = db.get(ApplicableSkillSnapshot, blueprint.skill_snapshot_id)
    for slot in slots:
        spec = db.scalar(select(InternshipTaskSpec).where(
            InternshipTaskSpec.slot_id == slot.id,
        ).order_by(InternshipTaskSpec.version.desc()).limit(1))
        if not spec:
            fail(409, "SPRINT_ACCEPTED_EVIDENCE_REQUIRED")
        rows = list(db.execute(select(InternshipSubmission, InternshipEvaluation).outerjoin(InternshipEvaluation).where(
            InternshipSubmission.task_id == spec.id,
        ).order_by(InternshipSubmission.version)))
        if any(not result or result.status in ("pending", "evaluating") for _, result in rows):
            fail(409, "SPRINT_EVALUATION_PENDING")
        approved = [(submission, result) for submission, result in rows if result and result.outcome == "APPROVED"]
        if not approved:
            fail(409, "SPRINT_ACCEPTED_EVIDENCE_REQUIRED")
        latest, accepted = approved[-1]
        evaluated = [result for _, result in rows if result and result.result and result.result.get("score") is not None]
        competencies = sorted(set(spec.content["skill_ids"] + spec.content["competency_ids"]))
        reference = f"task:{slot.number}"
        sources[reference] = {"scope": "technical", "competencies": competencies, "task_id": str(spec.id)}
        associated = associated_version_ids(db, workspace.id, [spec.id])
        artifacts = list(db.execute(select(InternshipArtifactVersion, InternshipArtifact.logical_path).join(
            InternshipArtifact, InternshipArtifact.id == InternshipArtifactVersion.artifact_id,
        ).where(InternshipArtifactVersion.workspace_id == workspace.id,
                 or_((InternshipArtifactVersion.slot_id == slot.id) & (InternshipArtifactVersion.specification_id == spec.id),
                     InternshipArtifactVersion.id.in_(associated)))
            .order_by(InternshipArtifactVersion.artifact_id, InternshipArtifactVersion.version)))
        tasks.append({
            "ref": reference, "task_id": spec.id, "specification": spec.content, "adaptation": spec.adaptation,
            "dependencies": spec.dependency_snapshot, "accepted_submission_id": latest.id,
            "accepted_manifest": latest.manifest, "accepted_evidence": latest.evidence,
            "initial_correctness": evaluated[0].result["score"] if evaluated else None,
            "accepted_correctness": accepted.result["score"],
            "revisions": [{"submission_id": item.id, "evaluation_id": result.id, "outcome": result.outcome,
                           "finding": result.result} for item, result in rows if result and result.status == "completed"],
            "artifacts": [{"version_id": version.id, "path": path, "hash": version.content_hash,
                           "submission_id": version.submission_id, "event_id": version.workplace_event_id,
                           "response_id": version.workplace_response_id} for version, path in artifacts],
        })
    workplace = workplace_handoff(db, student, workspace.id, sprint_number)
    for index, observation in enumerate(workplace["observations"], 1):
        if not observation["exclusion_reason"] and observation["dimension"] in DIMENSIONS:
            sources[f"workplace:{index}"] = {
                "scope": "workplace", "competencies": [observation["dimension"]],
                "observation": observation["observation"], "source_id": str(observation["source_id"]),
            }
    return jsonable_encoder({
        "sprint_number": sprint_number, "stack": workspace.locked_stack, "tasks": tasks, "workplace": workplace,
        "sources": sources, "skills": [entry.skill_id for entry in skills.skills],
        "timing_available": any(event.get("active_seconds") is not None for event in workplace["events"]),
    })


def technical_context(snapshot: dict) -> dict:
    """Send bounded, actual excerpts while keeping the complete snapshot privately persisted."""
    return {
        "stack": snapshot["stack"], "sprint": snapshot["sprint_number"],
        "tasks": [
            {"ref": task["ref"], "specification": task["specification"],
             "initial_correctness": task["initial_correctness"], "accepted_correctness": task["accepted_correctness"],
             "artifacts": task["artifacts"],
             "evidence_samples": {path: text[:900] for path, text in list(task["accepted_evidence"].items())[:8]},
             "feedback": [row["finding"].get("feedback", []) for row in task["revisions"][-3:] if row["finding"]]}
            for task in snapshot["tasks"]
        ],
    }
