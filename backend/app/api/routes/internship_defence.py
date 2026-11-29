"""Student endpoints for the timed sprint defence."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_student
from app.services import internship_defence as defence

router = APIRouter(prefix="/api/internships-v2/workspaces/{workspace_id}/sprints/{sprint}/defence", tags=["Phase 5 — Defence"])
Sprint = Annotated[int, Path(ge=1, le=4)]


class Submit(BaseModel):
    revision: int = Field(ge=0)


@router.get("")
def get(workspace_id: UUID, sprint: Sprint, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return defence.get_defence(db, student, workspace_id, sprint)


@router.post("/prepare")
async def prepare(workspace_id: UUID, sprint: Sprint, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await defence.prepare(db, student, workspace_id, sprint)


@router.post("/start")
def start(workspace_id: UUID, sprint: Sprint, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return defence.start(db, student, workspace_id, sprint)


@router.put("/answers/{question_id}")
def save(workspace_id: UUID, sprint: Sprint, question_id: str, payload: defence.SaveAnswer,
         db: Session = Depends(get_db), student: str = Depends(require_student)):
    return defence.save_answer(db, student, workspace_id, sprint, question_id, payload)


@router.post("/submit")
def submit(workspace_id: UUID, sprint: Sprint, payload: Submit,
           db: Session = Depends(get_db), student: str = Depends(require_student)):
    return defence.submit(db, student, workspace_id, sprint, payload.revision)


@router.post("/evaluate")
async def evaluate(workspace_id: UUID, sprint: Sprint, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await defence.evaluate(db, student, workspace_id, sprint)
