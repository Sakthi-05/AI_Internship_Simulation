"""Versioned student onboarding API."""

from contextlib import contextmanager
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_student
from app.models import TechnicalProfileRevision
from app.schemas.technical_onboarding import (
    AdditionalCreate, AdditionalSelection, AdditionalView, ApplicablePreview, CandidateCreate, CandidateView, Confirmation,
    DraftSelection, DraftView, FinalizedView, OnboardingStatus, RevisionView, SkillRatingsUpdate, TechnicalProfileView,
    TechnologyPreferencesUpdate, ValidationView, VersionedMutation,
)
from app.schemas.technology_stacks import StackRecommendations
from app.services import onboarding_validation as review
from app.services import technical_onboarding as service


router = APIRouter(prefix="/api/students/me", tags=["Module 1 — Technical onboarding"])
PROFILE = "/technical-profile-v2"
DRAFT = PROFILE + "/drafts/{revision_id}"


@contextmanager
def _write(db: Session):
    try:
        yield
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, {"code": "ONBOARDING_CONFLICT", "message": "The onboarding record changed. Reload and retry."}) from exc
    except Exception:
        db.rollback()
        raise


@router.get("/onboarding-status", response_model=OnboardingStatus)
def onboarding_status(db: Session = Depends(get_db), student: str = Depends(require_student)):
    return service.onboarding_status(db, student)


@router.get(PROFILE, response_model=TechnicalProfileView)
def technical_profile(db: Session = Depends(get_db), student: str = Depends(require_student)):
    return service.profile_view(db, student)


@router.get(PROFILE + "/history", response_model=list[FinalizedView])
def revision_history(db: Session = Depends(get_db), student: str = Depends(require_student)):
    rows = db.scalars(select(TechnicalProfileRevision).where(
        TechnicalProfileRevision.student_id == student, TechnicalProfileRevision.status.in_(("finalized", "superseded")),
    ).order_by(TechnicalProfileRevision.revision_number.desc())).all()
    return [service.finalized_view(db, revision) for revision in rows]


@router.post(PROFILE + "/drafts", response_model=RevisionView)
def create_draft(payload: DraftSelection, db: Session = Depends(get_db), student: str = Depends(require_student)):
    raise HTTPException(409, {"code": "STACK_FIRST_REQUIRED", "message": "Use the technical configuration endpoint."})


@router.get(DRAFT, response_model=DraftView)
def get_draft(revision_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return service.draft_view(db, service.owned_revision(db, student, revision_id))


@router.put(DRAFT + "/technology-preferences", response_model=DraftView)
def save_preferences(revision_id: UUID, payload: TechnologyPreferencesUpdate,
                     db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        draft = service.draft_for_write(db, student, revision_id, payload.expected_version)
        service.update_preferences(db, draft, payload)
        db.flush()
        return service.draft_view(db, draft)


@router.put(DRAFT + "/skill-ratings", response_model=DraftView)
def save_ratings(revision_id: UUID, payload: SkillRatingsUpdate,
                 db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        draft = service.draft_for_write(db, student, revision_id, payload.expected_version)
        service.update_skill_ratings(db, draft, payload)
        db.flush()
        return service.draft_view(db, draft)


@router.get(DRAFT + "/stack-recommendations", response_model=StackRecommendations)
def recommend(revision_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    draft = service.owned_revision(db, student, revision_id)
    if draft.status != "draft":
        service.error(409, "IMMUTABLE_REVISION", "Recommendations require an active draft.")
    return service.recommendation(db, draft)


@router.post(DRAFT + "/stack-candidates", response_model=CandidateView)
def add_candidate(revision_id: UUID, payload: CandidateCreate,
                  db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        draft = service.draft_for_write(db, student, revision_id, payload.expected_version)
        candidate = service.create_candidate(db, draft, payload)
        return CandidateView.model_validate(candidate, from_attributes=True)


@router.post(DRAFT + "/stack-candidates/{candidate_id}/validate", response_model=ValidationView)
async def validate_candidate(revision_id: UUID, candidate_id: UUID, payload: VersionedMutation,
                             db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        return await review.validate_candidate(db, student, revision_id, candidate_id, payload.expected_version)


@router.post(DRAFT + "/additional-inputs", response_model=AdditionalView, status_code=201)
def submit_additional(revision_id: UUID, payload: AdditionalCreate,
                      db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        draft = service.draft_for_write(db, student, revision_id, payload.expected_version)
        return service.additional_view(service.submit_additional(db, draft, payload))


@router.post(DRAFT + "/additional-inputs/{input_id}/validate", response_model=AdditionalView)
async def validate_additional(revision_id: UUID, input_id: UUID, payload: VersionedMutation,
                              db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        return await review.validate_additional(db, student, revision_id, input_id, payload.expected_version)


@router.put(DRAFT + "/additional-inputs/{input_id}/scope", response_model=AdditionalView)
def update_scope(revision_id: UUID, input_id: UUID, payload: AdditionalSelection,
                 db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        draft = service.draft_for_write(db, student, revision_id, payload.expected_version)
        item = service.additional_for(db, draft, input_id)
        review.change_scope(db, draft, item, payload)
        db.flush()
        return service.additional_view(item)


@router.get(DRAFT + "/applicable-skills", response_model=ApplicablePreview)
def applicable_skills(revision_id: UUID, candidate_id: UUID | None = None,
                      db: Session = Depends(get_db), student: str = Depends(require_student)):
    draft = service.owned_revision(db, student, revision_id)
    if draft.status != "draft":
        service.error(409, "IMMUTABLE_REVISION", "Use the finalized snapshot for historical skills.")
    candidate = service.candidate_for(db, draft, candidate_id) if candidate_id else service.active_candidate(db, draft)
    if candidate is None:
        service.error(409, "STACK_SELECTION_REQUIRED", "Select a stack candidate before previewing the scope.")
    return service.preview(db, draft, candidate)


@router.post(DRAFT + "/finalize", response_model=FinalizedView)
def finalize(revision_id: UUID, payload: Confirmation, db: Session = Depends(get_db), student: str = Depends(require_student)):
    raise HTTPException(409, {"code": "STACK_FIRST_REQUIRED", "message": "Finalize the approved stack-first configuration."})


@router.post(DRAFT + "/abandon", response_model=RevisionView)
def abandon(revision_id: UUID, payload: VersionedMutation,
            db: Session = Depends(get_db), student: str = Depends(require_student)):
    with _write(db):
        draft = service.draft_for_write(db, student, revision_id, payload.expected_version)
        draft.status = "abandoned"
        draft.updated_at = service.now()
        db.flush()
        return RevisionView.model_validate(draft)
