"""Serialize onboarding writes and keep legacy eligibility separate."""

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.models import StudentSuspension, TechnicalProfileRevision, User


def lock_student(db: Session, student_id: str, *, require_active_student: bool = False,
                 allow_suspended: bool = False) -> None:
    role = db.scalar(select(User.role).where(User.student_id == student_id).with_for_update())
    if require_active_student and role != "student":
        raise HTTPException(403 if role else 401, "An active student account is required.")
    if role == "student" and not allow_suspended:
        suspension = db.get(StudentSuspension, student_id)
        if suspension and suspension.restored_at is None:
            raise HTTPException(403, {"code": "ACCOUNT_SUSPENDED"})


def uses_versioned_onboarding(db: Session, student_id: str) -> bool:
    return db.scalar(
        select(TechnicalProfileRevision.id).where(TechnicalProfileRevision.student_id == student_id).limit(1)
    ) is not None


def check_legacy_access(db: Session, student_id: str, *, lock: bool = False) -> None:
    if lock:
        lock_student(db, student_id)
    if uses_versioned_onboarding(db, student_id):
        raise HTTPException(409, {
            "code": "VERSIONED_ONBOARDING_REQUIRED",
            "message": "Use versioned onboarding. Legacy profile writes and eligibility do not apply to this account.",
        })


def require_legacy_write(db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user)) -> None:
    check_legacy_access(db, user.student_id, lock=True)
