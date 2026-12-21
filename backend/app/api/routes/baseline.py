"""Authenticated versioned baseline preparation, delivery and review."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_student
from app.models import AssessmentAttempt
from app.schemas.baseline_assessment import AcknowledgeLegacy, AttemptView, BaselineStatus, HistoryItem, SaveAnswer, SavedAnswer
from app.services import baseline_lifecycle as lifecycle
from app.services.assessment_service import historical_result
from app.services.baseline_handoff import Handoff, current_handoff
from app.services.baseline_scoring import BaselineResult, result_view


router = APIRouter(prefix="/api/baseline-v2", tags=["Phase 1 — Baseline assessment"])


class LegacyDisposition(BaseModel):
    preserved_attempt_ids: list[UUID]


@router.get("/status", response_model=BaselineStatus)
def status(db: Session = Depends(get_db), student: str = Depends(require_student)):
    return lifecycle.status(db, student)


@router.post("/legacy-acknowledgement", response_model=LegacyDisposition)
def acknowledge_legacy(payload: AcknowledgeLegacy, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return LegacyDisposition(preserved_attempt_ids=lifecycle.acknowledge_legacy(db, student))


@router.post("/prepare", response_model=AttemptView)
async def prepare(db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await lifecycle.prepare(db, student)


@router.post("/{attempt_id}/retry", response_model=AttemptView)
async def retry(attempt_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await lifecycle.prepare(db, student, retry_id=attempt_id)


@router.post("/{attempt_id}/start", response_model=AttemptView)
def start(attempt_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return lifecycle.start(db, student, attempt_id)


@router.post("/{attempt_id}/cancel", response_model=AttemptView)
def cancel(attempt_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return lifecycle.cancel_preparation(db, student, attempt_id)


@router.get("/history", response_model=list[HistoryItem])
def history(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
            db: Session = Depends(get_db), student: str = Depends(require_student)):
    lifecycle.status(db, student)
    rows = db.scalars(select(AssessmentAttempt).where(AssessmentAttempt.student_id == student).order_by(
        AssessmentAttempt.created_at.desc(), AssessmentAttempt.id.desc(),
    ).limit(limit).offset(offset))
    return [
        HistoryItem(
            id=row.id, format=row.record_format, status=row.status, completed_at=row.completed_at, started_at=row.started_at,
            profile_revision_id=row.profile_revision_id, raw_correct_count=row.raw_correct_count,
            weighted_percentage=row.weighted_percentage, legacy_score=row.overall_score if row.record_format == "legacy" else None,
            initial_difficulty=row.initial_difficulty,
        ) for row in rows
    ]


@router.get("/history/legacy/{attempt_id}")
def legacy_detail(attempt_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return historical_result(db, student, attempt_id)


@router.get("/handoff", response_model=Handoff)
def handoff(db: Session = Depends(get_db), student: str = Depends(require_student)):
    lifecycle.status(db, student)
    return current_handoff(db, student)


@router.get("/{attempt_id}", response_model=AttemptView)
def attempt(attempt_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return lifecycle.attempt_view(db, lifecycle.reconcile(db, student, attempt_id))


@router.put("/{attempt_id}/answers/{question_id}", response_model=SavedAnswer)
def save_answer(attempt_id: UUID, question_id: str, payload: SaveAnswer,
                db: Session = Depends(get_db), student: str = Depends(require_student)):
    return lifecycle.save_answer(db, student, attempt_id, question_id, payload)


@router.post("/{attempt_id}/submit", response_model=BaselineResult)
def submit(attempt_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    row = lifecycle.reconcile(db, student, attempt_id, submit=True)
    if row.status != "finalized":
        lifecycle.fail(409, "ATTEMPT_NOT_STARTED")
    return result_view(row)


@router.get("/{attempt_id}/result", response_model=BaselineResult)
def result(attempt_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    row = lifecycle.reconcile(db, student, attempt_id)
    if row.status != "finalized":
        lifecycle.fail(409, "RESULT_NOT_READY")
    return result_view(row)


@router.post("/{attempt_id}/result/continue", status_code=204)
def continue_result(attempt_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    row = lifecycle.owned_attempt(db, student, attempt_id, lock=True)
    if row.status != "finalized":
        lifecycle.fail(409, "RESULT_NOT_READY")
    if row.results_continued_at is None:
        row.results_continued_at = lifecycle.now()
    db.commit()
