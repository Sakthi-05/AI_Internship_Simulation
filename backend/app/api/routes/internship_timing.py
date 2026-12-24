"""Student lifecycle and owner-only clock projections."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_student
from app.services.internship_timing import timing_view, transition
from app.services.internship_workspace import reconciled_workspace

router = APIRouter(prefix="/api/internships-v2/workspaces/{workspace_id}/timing", tags=["Internship timing"])


class Change(BaseModel):
    action: Literal["pause", "resume", "discontinue", "extension"]
    reason: str | None = Field(None, max_length=1000)
    request_id: UUID | None = None

    @field_validator("reason")
    @classmethod
    def clean(cls, value):
        return value.strip() or None if value else None


@router.get("")
def read(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    workspace = reconciled_workspace(db, student, workspace_id)
    response = timing_view(db, workspace) | {"status": workspace.status}
    db.commit()
    return response


@router.post("")
def change(workspace_id: UUID, payload: Change, db: Session = Depends(get_db), student: str = Depends(require_student)):
    workspace = transition(db, student, workspace_id, payload.action, payload.reason, payload.request_id)
    response = timing_view(db, workspace) | {"status": workspace.status}
    db.commit()
    return response
