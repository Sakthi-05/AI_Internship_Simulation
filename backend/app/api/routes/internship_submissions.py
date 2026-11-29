"""Authenticated task evidence submissions under the versioned workspace API."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_student
from app.models import InternshipSlot, InternshipTaskSpec
from app.services import internship_submissions as submissions
from app.services.internship_submission_evidence import ZIP_BYTES, archive_evidence
from app.services.internship_workspace import owned_workspace

router = APIRouter(prefix="/api/internships-v2", tags=["Phase 3 — Practical submissions"])
_TASK = "/workspaces/{workspace_id}/task/{task_id}"


@router.get("/workspaces/{workspace_id}/submitted-tasks")
def submitted_tasks(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    owned_workspace(db, student, workspace_id)
    query = select(InternshipTaskSpec, InternshipSlot).join(
        InternshipSlot, InternshipTaskSpec.slot_id == InternshipSlot.id,
    ).where(
        InternshipSlot.workspace_id == workspace_id, InternshipTaskSpec.started_at.is_not(None),
    ).order_by(InternshipSlot.sequence, InternshipTaskSpec.version.desc())
    return [
        {"task_id": spec.id, "slot_id": slot.id, "status": slot.status, "title": spec.content["title"],
         "sequence": slot.sequence, "specification_revision": spec.version}
        for spec, slot in db.execute(query)
    ]


@router.get(_TASK + "/submissions", response_model=submissions.EvidenceView)
def get_submissions(workspace_id: UUID, task_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return submissions.evidence_view(db, student, workspace_id, task_id)


@router.put(_TASK + "/draft", response_model=submissions.DraftView)
def save_draft(workspace_id: UUID, task_id: UUID, payload: submissions.DraftUpdate,
               db: Session = Depends(get_db), student: str = Depends(require_student)):
    return submissions.save_draft(db, student, workspace_id, task_id, payload)


@router.post(_TASK + "/submissions/document", response_model=submissions.SubmissionView)
def submit_document(workspace_id: UUID, task_id: UUID, payload: submissions.DocumentSubmit,
                    db: Session = Depends(get_db), student: str = Depends(require_student)):
    return submissions.submit(db, student, workspace_id, task_id, payload.request_id, revision=payload.revision)


@router.post(_TASK + "/submissions/zip", response_model=submissions.SubmissionView)
async def submit_zip(workspace_id: UUID, task_id: UUID, request_id: UUID, request: Request,
                     db: Session = Depends(get_db), student: str = Depends(require_student)):
    submissions.authorize_zip(db, student, workspace_id, task_id)
    db.commit()
    if request.headers.get("content-type", "").split(";")[0] != "application/zip":
        raise HTTPException(415, {"code": "ZIP_CONTENT_TYPE_REQUIRED"})
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > ZIP_BYTES:
            raise HTTPException(413, {"code": "ZIP_TOO_LARGE", "message": "Upload a ZIP archive of at most 5 MB."})
        data.extend(part)
    evidence = archive_evidence(bytes(data))
    return submissions.submit(db, student, workspace_id, task_id, request_id, archive=evidence)


@router.post(_TASK + "/submissions/{submission_id}/evaluate", response_model=submissions.SubmissionView)
async def evaluate_submission(workspace_id: UUID, task_id: UUID, submission_id: UUID, retry: bool = False,
                              db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await submissions.run_evaluation(db, student, workspace_id, task_id, submission_id, retry=retry)
