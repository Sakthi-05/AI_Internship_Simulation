"""Read the authoritative Phase 1 handoff for internship eligibility."""

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AssessmentAttempt, InternshipWorkspace, Simulation
from app.models.enums import SimulationStatus
from app.models.internship_workspace import IN_PROGRESS_WORKSPACE_STATES
from app.schemas.technical_onboarding import FinalizedView
from app.schemas.technology_stacks import CatalogueVersions
from app.services.baseline_allocation import ASSESSMENT_VERSION, SCORING_VERSION
from app.services.baseline_lifecycle import FORMAT, fail
from app.services.baseline_scoring import BaselineResult, result_view
from app.services.technical_onboarding import active_revision, finalized_view, versions_for
from app.services.technology_stack_service import catalogue_versions


class Handoff(BaseModel):
    student_id: str
    profile: FinalizedView
    result: BaselineResult
    catalogue_versions: CatalogueVersions
    confirmed_technologies: list[dict]
    phase2_generation_authorized: bool = False


def current_handoff(db: Session, student_id: str) -> Handoff:
    profile = active_revision(db, student_id, "finalized")
    versions = catalogue_versions()
    if not profile or versions_for(profile) != versions.model_dump():
        fail(409, "CURRENT_BASELINE_REQUIRED")
    attempt = db.scalar(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == student_id,
        AssessmentAttempt.record_format == FORMAT,
        AssessmentAttempt.profile_revision_id == profile.id,
        AssessmentAttempt.status == "finalized",
    ).order_by(AssessmentAttempt.completed_at.desc(), AssessmentAttempt.id.desc()).limit(1))
    if (
        not attempt or attempt.assessment_spec_version != ASSESSMENT_VERSION
        or attempt.scoring_spec_version != SCORING_VERSION
        or attempt.initial_difficulty not in {"BEGINNER", "INTERMEDIATE", "ADVANCED"}
    ):
        fail(409, "CURRENT_BASELINE_REQUIRED")
    snapshot = attempt.skill_snapshot
    if (
        not snapshot or not snapshot.confirmed_stack or not snapshot.skills
        or snapshot.snapshot_version != "1"
        or any(snapshot.catalogue_versions.get(key) != value for key, value in versions.model_dump().items())
    ):
        fail(409, "CURRENT_BASELINE_REQUIRED")
    finalized = finalized_view(db, profile)
    result = result_view(attempt)
    if (
        finalized.snapshot_id != result.skill_snapshot_id
        or finalized.confirmed_stack_id != result.confirmed_stack_id
        or result.score.initial_difficulty != attempt.initial_difficulty
    ):
        fail(409, "CURRENT_BASELINE_REQUIRED")
    return Handoff(
        student_id=student_id, profile=finalized, result=result, catalogue_versions=versions,
        confirmed_technologies=snapshot.confirmed_stack.candidate.normalized_choices,
    )


def require_internship_eligibility(db: Session, student_id: str) -> Handoff:
    """Call under the student write lock when reserving or confirming a candidate."""
    handoff = current_handoff(db, student_id)
    simulation = db.scalar(select(Simulation.id).where(
        Simulation.student_id == student_id,
        Simulation.status.in_((SimulationStatus.NOT_STARTED, SimulationStatus.IN_PROGRESS)),
    ).limit(1))
    workspace = db.scalar(select(InternshipWorkspace.id).where(
        InternshipWorkspace.student_id == student_id,
        InternshipWorkspace.status.in_(IN_PROGRESS_WORKSPACE_STATES),
    ).limit(1))
    if simulation or workspace:
        fail(409, "ACTIVE_INTERNSHIP")
    return handoff
