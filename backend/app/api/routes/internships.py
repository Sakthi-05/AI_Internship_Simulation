"""Authenticated Phase 2 eligibility and fixed role frameworks."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_student
from app.models import InternshipArtifact, InternshipArtifactVersion, InternshipSubmission, WorkplaceResponse
from app.services.baseline_handoff import require_internship_eligibility
from app.services.baseline_lifecycle import fail
from app.services.internship_artifacts import ArtifactReference, latest_artifacts
from app.services.internship_blueprint import BlueprintFailure
from app.services.internship_blueprint_lifecycle import CandidateView, current_candidates, prepare, status
from app.services.internship_framework import FRAMEWORKS, RoleFramework
from app.services.internship_tasks import TaskView, current_task, generate_current, start_task
from app.services.internship_workspace import (
    WorkspaceSummary, WorkspaceView, confirm, current_workspace, history, owned_workspace, reconciled_workspace, workspace_view,
)


router = APIRouter(prefix="/api/internships-v2", tags=["Phase 2 — Internships"])


class EligibilityView(BaseModel):
    profile_revision_id: UUID
    confirmed_stack_id: UUID
    skill_snapshot_id: UUID
    baseline_attempt_id: UUID
    domain_id: str
    role_id: str
    initial_difficulty: Literal["BEGINNER", "INTERMEDIATE", "ADVANCED"]


@router.get("/eligibility", response_model=EligibilityView)
def eligibility(db: Session = Depends(get_db), student: str = Depends(require_student)):
    handoff = require_internship_eligibility(db, student)
    return EligibilityView(
        profile_revision_id=handoff.profile.revision.id,
        confirmed_stack_id=handoff.profile.confirmed_stack_id,
        skill_snapshot_id=handoff.profile.snapshot_id,
        baseline_attempt_id=handoff.result.attempt_id,
        domain_id=handoff.profile.revision.domain_id,
        role_id=handoff.profile.revision.role_id,
        initial_difficulty=handoff.result.score.initial_difficulty,
    )


@router.get("/frameworks/{role_id}", response_model=RoleFramework)
def framework(role_id: str, _: str = Depends(require_student)):
    definition = FRAMEWORKS.get(role_id)
    if definition is None:
        raise HTTPException(404, {"code": "ROLE_FRAMEWORK_NOT_FOUND"})
    return definition


@router.post("/blueprints/prepare", response_model=CandidateView)
async def prepare_blueprint(db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await _prepare(db, student)


@router.get("/blueprints", response_model=list[CandidateView])
def get_blueprints(db: Session = Depends(get_db), student: str = Depends(require_student)):
    return current_candidates(db, student)


@router.get("/blueprints/{candidate_id}", response_model=CandidateView)
def get_blueprint(candidate_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return status(db, student, candidate_id)


@router.post("/blueprints/{candidate_id}/retry", response_model=CandidateView)
async def retry_blueprint(candidate_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await _prepare(db, student, retry_id=candidate_id)


@router.post("/blueprints/{candidate_id}/alternative", response_model=CandidateView)
async def alternative_blueprint(candidate_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await _prepare(db, student, original_id=candidate_id)


@router.post("/blueprints/{candidate_id}/confirm", response_model=WorkspaceView)
async def confirm_blueprint(candidate_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    workspace = confirm(db, student, candidate_id)
    if workspace.sprints[0].slots[0].status == "eligible":
        await generate_current(db, student, workspace.id)
    return workspace_view(db, owned_workspace(db, student, workspace.id))


@router.get("/history", response_model=list[WorkspaceSummary])
def internship_history(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                       db: Session = Depends(get_db), student: str = Depends(require_student)):
    return history(db, student, limit, offset)


@router.get("/current", response_model=WorkspaceView | None)
def get_current_internship(db: Session = Depends(get_db), student: str = Depends(require_student)):
    return current_workspace(db, student)


@router.get("/workspaces/{workspace_id}", response_model=WorkspaceView)
def get_workspace(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    response = workspace_view(db, reconciled_workspace(db, student, workspace_id))
    db.commit()
    return response


@router.get("/workspaces/{workspace_id}/artifacts", response_model=list[ArtifactReference])
def get_artifacts(workspace_id: UUID, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                  db: Session = Depends(get_db), student: str = Depends(require_student)):
    workspace = owned_workspace(db, student, workspace_id)
    return latest_artifacts(db, workspace.id, limit=limit, offset=offset)


@router.get("/workspaces/{workspace_id}/artifacts/{version_id}")
def read_artifact(workspace_id: UUID, version_id: UUID,
                  db: Session = Depends(get_db), student: str = Depends(require_student)):
    owned_workspace(db, student, workspace_id)
    row = db.execute(select(InternshipArtifactVersion, InternshipArtifact.logical_path).join(
        InternshipArtifact, InternshipArtifact.id == InternshipArtifactVersion.artifact_id,
    ).where(InternshipArtifactVersion.id == version_id,
            InternshipArtifactVersion.workspace_id == workspace_id)).one_or_none()
    if row is None:
        fail(404, "ARTIFACT_VERSION_NOT_FOUND")
    version, logical_path = row
    origin = (db.get(WorkplaceResponse, version.workplace_response_id) if version.workplace_response_id else
              db.get(InternshipSubmission, version.submission_id))
    content = None
    if origin and version.content_hash:
        match = next((entry["path"] for entry in origin.manifest if entry["sha256"] == version.content_hash), None)
        content = origin.evidence.get(match)
    return {"path": logical_path, "version": version.version, "content": content}


@router.get("/workspaces/{workspace_id}/task", response_model=TaskView | None)
def get_current_task(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return current_task(db, student, workspace_id)


@router.post("/workspaces/{workspace_id}/task/retry", response_model=TaskView | None)
async def retry_current_task(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await generate_current(db, student, workspace_id, retry=True)


@router.post("/workspaces/{workspace_id}/task/prepare", response_model=TaskView | None)
async def prepare_current_task(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await generate_current(db, student, workspace_id)


@router.post("/workspaces/{workspace_id}/task/{task_id}/start", response_model=TaskView)
def start_current_task(workspace_id: UUID, task_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return start_task(db, student, workspace_id, task_id)


async def _prepare(
    db: Session, student: str, *, original_id: UUID | None = None, retry_id: UUID | None = None,
) -> CandidateView:
    try:
        return await prepare(db, student, original_id=original_id, retry_id=retry_id)
    except BlueprintFailure as exc:
        raise HTTPException(409, {"code": exc.code}) from None
