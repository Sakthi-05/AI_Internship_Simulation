"""Canonical baseline preparation and deadline enforcement."""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ApplicableSkillSnapshot, AssessmentAnswer, AssessmentAttempt, ConfirmedTechnologyStack
from app.models.assessment import BASELINE_ACTIVE_STATES
from app.schemas.baseline_assessment import AttemptView, BaselineStatus, PublicQuestion, SaveAnswer, SavedAnswer
from app.schemas.baseline_snapshot import PrivateBaselineSnapshot
from app.services.baseline_allocation import (
    allocate_calibrated, allocate_personalized,
)
from app.services.baseline_generation import GENERATION_TIMEOUT, GenerationFailure, generate_verified
from app.services.onboarding_access import has_active_internship, lock_student
from app.services.simulation_capabilities import PERSONALIZED_ASSESSMENT, STACK_FIRST, WEIGHTED_ASSESSMENT, WEIGHTED_SCORING
from app.services.technical_onboarding import active_revision, versions_for
from app.services.technical_skill_catalogue import SkillCatalogueValidationError
from app.services.technology_stack_service import catalogue_versions


FORMAT = "baseline_v2"
DURATION = timedelta(minutes=30)
LEASE = timedelta(seconds=GENERATION_TIMEOUT + 30)


def now() -> datetime:
    return datetime.now(timezone.utc)


def fail(status: int, code: str):
    raise HTTPException(status, {"code": code})


def owned_attempt(db: Session, student_id: str, attempt_id: UUID, *, lock: bool = False) -> AssessmentAttempt:
    query = select(AssessmentAttempt).where(
        AssessmentAttempt.id == attempt_id, AssessmentAttempt.student_id == student_id,
        AssessmentAttempt.record_format == FORMAT,
    ).execution_options(populate_existing=True)
    attempt = db.scalar(query.with_for_update() if lock else query)
    if not attempt:
        fail(404, "ATTEMPT_NOT_FOUND")
    return attempt


def legacy_unfinished(db: Session, student_id: str, *, lock: bool = False) -> list[AssessmentAttempt]:
    query = select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == student_id, AssessmentAttempt.record_format == "legacy",
        AssessmentAttempt.status == "in_progress",
    ).order_by(AssessmentAttempt.id)
    return list(db.scalars(query.with_for_update() if lock else query))


def acknowledge_legacy(db: Session, student_id: str) -> list[UUID]:
    lock_student(db, student_id, require_active_student=True)
    if not active_revision(db, student_id, "finalized"):
        fail(409, "FINALIZED_PROFILE_REQUIRED")
    rows = legacy_unfinished(db, student_id, lock=True)
    for row in rows:
        row.status = "abandoned"
        row.generation_metadata = dict(row.generation_metadata or {}) | {
            "legacy_disposition": {"reason": "student_acknowledged_v2_transition", "at": now().isoformat()}
        }
    ids = [row.id for row in rows]
    db.commit()
    return ids


def _find_attempt(db: Session, student_id: str, revision_id: UUID | None) -> AssessmentAttempt | None:
    query = select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == student_id, AssessmentAttempt.record_format == FORMAT,
        AssessmentAttempt.status.in_(BASELINE_ACTIVE_STATES),
    )
    active = db.scalar(query)
    if active or not revision_id:
        return active
    return db.scalar(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == student_id, AssessmentAttempt.record_format == FORMAT,
        AssessmentAttempt.profile_revision_id == revision_id, AssessmentAttempt.status == "finalized",
    ).order_by(AssessmentAttempt.completed_at.desc(), AssessmentAttempt.id.desc()).limit(1))


def _blockers(db: Session, student_id: str, revision) -> tuple[list[str], list[UUID]]:
    from app.services.stack_first_onboarding import approved_goal, profile_for

    blockers = []
    legacy = [row.id for row in legacy_unfinished(db, student_id)]
    if not revision:
        blockers.append("FINALIZED_PROFILE_REQUIRED")
    elif revision.rating_semantics_version != STACK_FIRST or versions_for(revision) != catalogue_versions().model_dump():
        blockers.append("UPDATED_PROFILE_REQUIRED")
    if not approved_goal(profile_for(db, student_id)):
        blockers.append("CAREER_GOAL_APPROVAL_REQUIRED")
    if active_revision(db, student_id, "draft"):
        blockers.append("CURRENT_CONFIGURATION_REQUIRED")
    if legacy:
        blockers.append("LEGACY_ACKNOWLEDGEMENT_REQUIRED")
    if has_active_internship(db, student_id):
        blockers.append("ACTIVE_INTERNSHIP")
    return blockers, legacy


def snapshot_for(attempt: AssessmentAttempt) -> PrivateBaselineSnapshot:
    return PrivateBaselineSnapshot.model_validate(attempt.assessment_snapshot)


def _saved(db: Session, attempt_id: UUID) -> list[AssessmentAnswer]:
    return list(db.scalars(select(AssessmentAnswer).where(
        AssessmentAnswer.attempt_id == attempt_id, AssessmentAnswer.record_format == FORMAT,
    )))


def answer_view(row: AssessmentAnswer) -> SavedAnswer:
    return SavedAnswer(question_id=row.snapshot_question_id, selected_option_id=row.selected_option_id, saved_at=row.saved_at)


def attempt_view(db: Session, attempt: AssessmentAttempt) -> AttemptView:
    questions, answers = [], []
    saved = _saved(db, attempt.id) if attempt.started_at else []
    if attempt.status == "started":
        questions = [
            PublicQuestion(
                id=item.question_id, order=item.display_order, prompt=item.prompt,
                options=[option.model_dump() for option in item.options],
                primary_skill_id=item.primary_skill_id, complexity=item.complexity, importance=item.importance,
                target_level=item.target_level,
            ) for item in snapshot_for(attempt).questions
        ]
        by_id = {row.snapshot_question_id: row for row in saved}
        answers = [answer_view(by_id[item.id]) for item in questions if item.id in by_id]
    count = sum(row.selected_option_id is not None for row in saved)
    return AttemptView(
        id=attempt.id, status=attempt.status, profile_revision_id=attempt.profile_revision_id,
        assessment_version=attempt.assessment_spec_version, started_at=attempt.started_at, deadline_at=attempt.deadline_at,
        server_time=now(), failure_code=(attempt.failure_info or {}).get("code"),
        questions=questions, saved_answers=answers, answered_count=count, unanswered_count=24 - count,
        **({"instructions": "24 MCQs: 12 personalised and 12 calibration questions. Correct answers earn full weight; "
                            "incorrect and unanswered answers earn zero. Calibration answers determine initial difficulty."}
           if attempt.assessment_spec_version == PERSONALIZED_ASSESSMENT else
           {"instructions": "24 personalised MCQs. Correct answers earn 1, 2 or 3 marks for Beginner, Intermediate or Advanced questions. "
                            "Incorrect and unanswered questions earn zero."}
           if attempt.assessment_spec_version == WEIGHTED_ASSESSMENT else {}),
    )


def _lease_expired(attempt: AssessmentAttempt) -> bool:
    value = (attempt.generation_metadata or {}).get("lease_until")
    return not value or datetime.fromisoformat(value) <= now()


def status(db: Session, student_id: str) -> BaselineStatus:
    revision = active_revision(db, student_id, "finalized")
    attempt = _find_attempt(db, student_id, revision.id if revision else None)
    blockers, legacy = _blockers(db, student_id, revision)
    if attempt:
        attempt = reconcile(db, student_id, attempt.id)
    return BaselineStatus(
        attempt=attempt_view(db, attempt) if attempt else None, blockers=blockers, legacy_unfinished_ids=legacy,
        eligible_to_prepare=not blockers and (not attempt or attempt.status in ("generation_failed", "generation_pending")),
    )


async def prepare(db: Session, student_id: str, *, retry_id: UUID | None = None) -> AttemptView:
    lock_student(db, student_id, require_active_student=True)
    revision = active_revision(db, student_id, "finalized")
    attempt = _find_attempt(db, student_id, revision.id if revision else None)
    if retry_id:
        target = owned_attempt(db, student_id, retry_id)
        if not attempt or target.id != attempt.id:
            fail(409, "ATTEMPT_NOT_CURRENT")
    if attempt and attempt.status not in ("generation_pending", "generation_failed", "generating"):
        current_id = attempt.id
        db.commit()
        return attempt_view(db, reconcile(db, student_id, current_id))
    blockers, _ = _blockers(db, student_id, revision)
    if blockers:
        raise HTTPException(409, {"code": "BASELINE_BLOCKED", "blockers": blockers})
    if attempt:
        attempt = owned_attempt(db, student_id, attempt.id, lock=True)
        if attempt.profile_revision_id != revision.id:
            fail(409, "ATTEMPT_NOT_CURRENT")
        if attempt.status not in ("generation_pending", "generation_failed", "generating"):
            current_id = attempt.id
            db.commit()
            return attempt_view(db, reconcile(db, student_id, current_id))
        if (attempt.status == "generating" and not _lease_expired(attempt)) or (attempt.status == "generation_failed" and not retry_id):
            view = attempt_view(db, attempt)
            db.commit()
            return view
    confirmed = db.scalar(select(ConfirmedTechnologyStack).where(ConfirmedTechnologyStack.profile_revision_id == revision.id))
    if not confirmed:
        fail(409, "CONFIRMED_STACK_REQUIRED")
    snapshot = db.get(ApplicableSkillSnapshot, attempt.skill_snapshot_id) if attempt else db.scalar(
        select(ApplicableSkillSnapshot).where(
            ApplicableSkillSnapshot.profile_revision_id == revision.id,
            ApplicableSkillSnapshot.confirmed_stack_id == confirmed.id,
        ).order_by(ApplicableSkillSnapshot.created_at, ApplicableSkillSnapshot.id).limit(1)
    )
    versions = catalogue_versions()
    if not snapshot or any(snapshot.catalogue_versions.get(key) != value for key, value in versions.model_dump().items()):
        fail(409, "UPDATED_PROFILE_REQUIRED")
    try:
        allocator = allocate_calibrated if attempt and attempt.assessment_spec_version == PERSONALIZED_ASSESSMENT else allocate_personalized
        plan = allocator(snapshot.id, revision.role_id, versions, snapshot.skills)
    except (SkillCatalogueValidationError, ValueError) as exc:
        raise HTTPException(409, {"code": "INVALID_SKILL_SNAPSHOT", "message": str(exc)}) from exc
    if not attempt:
        attempt = AssessmentAttempt(
            student_id=student_id, record_format=FORMAT, profile_revision_id=revision.id, skill_snapshot_id=snapshot.id,
            assessment_spec_version=WEIGHTED_ASSESSMENT, scoring_spec_version=WEIGHTED_SCORING,
        )
        db.add(attempt)
    else:
        previous_plan = (attempt.generation_metadata or {}).get("plan")
        if previous_plan is not None and previous_plan.get("fingerprint") != plan.fingerprint:
            fail(409, "ALLOCATION_CHANGED")
    token = str(uuid4())
    attempt.status = "generating"
    attempt.failure_info = None
    attempt.generation_metadata = {
        "plan": plan.model_dump(mode="json"), "lease": token, "lease_until": (now() + LEASE).isoformat(),
    }
    domain_id = revision.domain_id
    # Use only canonical normalized choices. Never send preference or account information.
    stack = [
        {key: item[key] for key in ("technology_id", "technology_label", "purposes") if key in item}
        for item in confirmed.candidate.normalized_choices
    ]
    db.flush()
    attempt_id, snapshot_id = attempt.id, snapshot.id
    db.commit()
    failure = None
    from app.services.internship_telemetry import mark_published, observe

    async with observe(db, None, UUID(token), "baseline_generation", reference_id=attempt_id) as telemetry:
        try:
            verified = await generate_verified(plan, domain_id, stack)
        except GenerationFailure as exc:
            failure = exc
        telemetry.outcome = failure.code if failure else "validated"
    attempt = owned_attempt(db, student_id, attempt_id, lock=True)
    metadata = attempt.generation_metadata or {}
    if attempt.status == "generating" and metadata.get("lease") == token and attempt.skill_snapshot_id == snapshot_id:
        attempt.generation_metadata = {"plan": metadata["plan"]}
        if failure:
            attempt.status = "generation_failed"
            attempt.failure_info = {"code": failure.code, "cycles": failure.cycles, "retryable": True}
        else:
            attempt.assessment_snapshot = verified.model_dump(mode="json")
            attempt.status = "ready"
            mark_published(db, UUID(token))
    view = attempt_view(db, attempt)
    db.commit()
    return view


def reconcile(db: Session, student_id: str, attempt_id: UUID, *, submit: bool = False, hold: bool = False) -> AssessmentAttempt:
    attempt = owned_attempt(db, student_id, attempt_id, lock=True)
    instant = now()
    if attempt.status == "generating" and _lease_expired(attempt):
        attempt.status = "generation_failed"
        attempt.failure_info = {"code": "generation_interrupted", "retryable": True}
    if attempt.status == "started" and (submit or instant >= attempt.deadline_at):
        attempt.status = "submitted"
        attempt.submission_reason = "expired" if instant >= attempt.deadline_at else "early"
        attempt.submitted_at = instant
        # Commit the cutoff before scoring. A crash can retry submitted without reopening.
        db.commit()
        attempt = owned_attempt(db, student_id, attempt_id, lock=True)
    if attempt.status == "submitted":
        from app.services.baseline_scoring import finalize_attempt

        finalize_attempt(db, attempt, _saved(db, attempt.id), instant)
    if not hold:
        db.commit()
    return attempt


def start(db: Session, student_id: str, attempt_id: UUID) -> AttemptView:
    lock_student(db, student_id, require_active_student=True)
    attempt = reconcile(db, student_id, attempt_id, hold=True)
    if attempt.status == "ready":
        if (
            attempt.profile_revision.status != "finalized"
            or attempt.assessment_spec_version not in {PERSONALIZED_ASSESSMENT, WEIGHTED_ASSESSMENT}
        ):
            fail(409, "UPDATED_PROFILE_REQUIRED")
        blockers, _ = _blockers(db, student_id, attempt.profile_revision)
        if blockers:
            raise HTTPException(409, {"code": "BASELINE_BLOCKED", "blockers": blockers})
        attempt.started_at = now()
        attempt.deadline_at = attempt.started_at + DURATION
        attempt.status = "started"
    elif attempt.status not in ("started", "finalized"):
        fail(409, "ATTEMPT_NOT_READY")
    db.flush()
    result = attempt_view(db, attempt)
    db.commit()
    return result


def cancel_preparation(db: Session, student_id: str, attempt_id: UUID) -> AttemptView:
    attempt = owned_attempt(db, student_id, attempt_id, lock=True)
    if attempt.status in ("generation_pending", "generating", "generation_failed", "ready"):
        attempt.status = "cancelled"
        attempt.generation_metadata = {
            key: value for key, value in (attempt.generation_metadata or {}).items()
            if key not in {"lease", "lease_until"}
        }
    elif attempt.status != "cancelled":
        fail(409, "ASSESSMENT_ALREADY_STARTED")
    result = attempt_view(db, attempt)
    db.commit()
    return result


def save_answer(db: Session, student_id: str, attempt_id: UUID, question_id: str, payload: SaveAnswer) -> SavedAnswer:
    attempt = reconcile(db, student_id, attempt_id, hold=True)
    if attempt.status != "started" or now() >= attempt.deadline_at:
        db.commit()
        fail(409, "ANSWER_WINDOW_CLOSED")
    question = next((row for row in snapshot_for(attempt).questions if row.question_id == question_id), None)
    if question is None:
        fail(404, "QUESTION_NOT_FOUND")
    if payload.option_id is not None and payload.option_id not in {option.id for option in question.options}:
        fail(422, "INVALID_OPTION")
    row = db.scalar(select(AssessmentAnswer).where(
        AssessmentAnswer.attempt_id == attempt.id, AssessmentAnswer.snapshot_question_id == question_id,
        AssessmentAnswer.record_format == FORMAT,
    ))
    if payload.expected_saved_at != (row.saved_at if row else None):
        db.rollback()
        raise HTTPException(409, {"code": "STALE_ANSWER"})
    saved_at = now()
    if row and saved_at <= row.saved_at:
        saved_at = row.saved_at + timedelta(microseconds=1)
    if saved_at >= attempt.deadline_at:
        db.rollback()
        reconcile(db, student_id, attempt_id)
        fail(409, "ANSWER_WINDOW_CLOSED")
    if not row:
        row = AssessmentAnswer(attempt_id=attempt.id, record_format=FORMAT, snapshot_question_id=question_id)
        db.add(row)
    row.selected_option_id = payload.option_id
    row.saved_at = saved_at
    result = answer_view(row)
    db.commit()
    return result


def reconcile_pending(db: Session, limit: int = 100) -> None:
    from sqlalchemy import or_

    attempts = db.execute(select(AssessmentAttempt.id, AssessmentAttempt.student_id).where(
        AssessmentAttempt.record_format == FORMAT,
        or_(AssessmentAttempt.status == "submitted",
            (AssessmentAttempt.status == "started") & (AssessmentAttempt.deadline_at <= now())),
    ).order_by(AssessmentAttempt.deadline_at).limit(limit)).all()
    db.commit()
    for attempt_id, student_id in attempts:
        try:
            reconcile(db, student_id, attempt_id)
        except Exception:
            import logging

            db.rollback()
            logging.getLogger(__name__).exception("Baseline reconciliation failed for attempt %s", attempt_id)


def reconcile_pending_for_student(db: Session, student_id: str, revision_id: UUID) -> bool:
    attempt = _find_attempt(db, student_id, revision_id)
    return bool(
        attempt and attempt.profile_revision_id == revision_id
        and reconcile(db, student_id, attempt.id).status == "finalized"
    )
