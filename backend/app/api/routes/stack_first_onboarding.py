"""Authenticated stack-first onboarding operations."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.routes.technical_onboarding import _write
from app.core.database import get_db
from app.core.security import require_student
from app.schemas.stack_first_onboarding import (
    DomainSelection, DraftConfiguration, GoalReview, PopularStacks, RatingsSubmission, StackFeedback,
    StackSelection, StackToken,
)
from app.schemas.technical_onboarding import FinalizedView
from app.services import stack_first_onboarding as service
from app.services.stack_first_review import popular_scope
from app.services.technical_domain_catalog import list_roles_for_domain

router = APIRouter(prefix="/api/students/me/technical-profile-v2", tags=["Stack-first onboarding"])


@router.get("/configuration")
def configuration(db: Session = Depends(get_db), student: str = Depends(require_student)):
    return service.status(db, student)


@router.post("/career-goal/validate", response_model=GoalReview)
async def validate_goal(db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        return await service.validate_goal(db, student)


@router.get("/domains/{domain_id}/popular-stacks", response_model=PopularStacks)
def popular_stacks(domain_id: str, student: str = Depends(require_student)):
    if not list_roles_for_domain(domain_id):
        raise HTTPException(404, {"code": "UNSUPPORTED_DOMAIN", "field": "domain_id"})
    return {"domain_id": domain_id, "stacks": popular_scope(domain_id)}


@router.put("/configuration/domain", response_model=DraftConfiguration, response_model_exclude_none=True)
def select_domain(payload: DomainSelection, db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        return service.draft_state(db, service.select_domain(db, student, payload.domain_id, payload.expected_version))


@router.post("/configuration/stack", response_model=DraftConfiguration | StackFeedback, response_model_exclude_none=True)
async def select_stack(payload: StackSelection, db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        return await service.select_stack(db, student, payload)


@router.post("/configuration/stack/confirm", response_model=DraftConfiguration, response_model_exclude_none=True)
def confirm_stack(payload: StackToken, db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        return service.confirm_stack(db, student, payload)


@router.put("/configuration/ratings", response_model=DraftConfiguration, response_model_exclude_none=True)
def rate_skills(payload: RatingsSubmission, db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        return service.save_ratings(db, student, payload)


@router.post("/configuration/finalize", response_model=FinalizedView)
def finalize(payload: StackToken, db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        return service.finalize(db, student, payload)
