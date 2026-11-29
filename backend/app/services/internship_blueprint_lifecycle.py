"""Reserve, recover and publish student-owned verified blueprint candidates."""

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InternshipBlueprint, InternshipWorkspace
from app.schemas.internship_blueprint import Blueprint
from app.services.baseline_handoff import Handoff, current_handoff, require_internship_eligibility
from app.services.baseline_lifecycle import fail, now
from app.services.internship_blueprint import (
    BLUEPRINT_VERSION, GENERATION_TIMEOUT, BlueprintFailure, build_context, generate_verified,
)
from app.services.internship_framework import FRAMEWORK_VERSION
from app.services.onboarding_access import lock_student


class CandidateView(BaseModel):
    id: UUID
    status: Literal["generating", "verified", "failed"]
    original_id: UUID | None
    profile_revision_id: UUID
    framework_version: str
    blueprint_version: str
    verified_at: datetime | None
    failure_code: str | None
    blueprint: Blueprint | None


def view(row: InternshipBlueprint) -> CandidateView:
    return CandidateView(
        id=row.id, status=row.status, original_id=row.original_id,
        profile_revision_id=row.profile_revision_id, framework_version=row.framework_version,
        blueprint_version=row.blueprint_version, verified_at=row.verified_at.astimezone(timezone.utc) if row.verified_at else None,
        failure_code=row.failure_code, blueprint=Blueprint.model_validate(row.content) if row.content else None,
    )


def owned_candidate(db: Session, student: str, candidate_id: UUID) -> InternshipBlueprint:
    row = db.scalar(select(InternshipBlueprint).where(
        InternshipBlueprint.id == candidate_id, InternshipBlueprint.student_id == student,
    ))
    if row is None:
        fail(404, "BLUEPRINT_NOT_FOUND")
    return row


def bindings(handoff: Handoff) -> dict:
    return {
        "profile_revision_id": handoff.profile.revision.id,
        "confirmed_stack_id": handoff.profile.confirmed_stack_id,
        "skill_snapshot_id": handoff.profile.snapshot_id,
        "baseline_attempt_id": handoff.result.attempt_id,
        "specification_versions": handoff.catalogue_versions.model_dump() | {
            "assessment": handoff.result.assessment_version, "scoring": handoff.result.scoring_version,
        },
        "framework_version": FRAMEWORK_VERSION,
        "blueprint_version": BLUEPRINT_VERSION,
    }


def assert_current(row: InternshipBlueprint, handoff: Handoff) -> None:
    if any(getattr(row, key) != value for key, value in bindings(handoff).items()):
        fail(409, "STALE_BLUEPRINT")


def _failed(row: InternshipBlueprint, code: str, cycles: int = 0, attempts: tuple[dict, ...] = ()) -> None:
    row.status = "failed"
    row.failure_code = code
    row.lease_token = row.lease_until = None
    row.generation_metadata = [*row.generation_metadata, {"code": code, "cycles": cycles, "attempts": list(attempts)}]


def _reconcile(row: InternshipBlueprint) -> None:
    if row.status == "generating" and row.lease_until <= now():
        _failed(row, "generation_interrupted")


def round_consumed(db: Session, candidate: InternshipBlueprint) -> bool:
    return db.scalar(select(InternshipWorkspace.id).join(
        InternshipBlueprint, InternshipBlueprint.id == InternshipWorkspace.blueprint_id,
    ).where(
        InternshipBlueprint.student_id == candidate.student_id,
        InternshipBlueprint.baseline_attempt_id == candidate.baseline_attempt_id,
        InternshipBlueprint.round_number == candidate.round_number,
    ).limit(1)) is not None


def _latest_round(db: Session, student: str, baseline_attempt_id: UUID) -> InternshipBlueprint | None:
    return db.scalar(select(InternshipBlueprint).where(
        InternshipBlueprint.student_id == student, InternshipBlueprint.baseline_attempt_id == baseline_attempt_id,
        InternshipBlueprint.ordinal == 1,
    ).order_by(InternshipBlueprint.round_number.desc()).limit(1))


def status(db: Session, student: str, candidate_id: UUID) -> CandidateView:
    lock_student(db, student, require_active_student=True)
    row = owned_candidate(db, student, candidate_id)
    _reconcile(row)
    response = view(row)
    db.commit()
    return response


def current_candidates(db: Session, student: str) -> list[CandidateView]:
    lock_student(db, student, require_active_student=True)
    attempt_id = current_handoff(db, student).result.attempt_id
    latest = _latest_round(db, student, attempt_id)
    if latest is None or round_consumed(db, latest):
        db.commit()
        return []
    rows = db.scalars(select(InternshipBlueprint).where(
        InternshipBlueprint.student_id == student, InternshipBlueprint.baseline_attempt_id == attempt_id,
        InternshipBlueprint.round_number == latest.round_number,
    ).order_by(InternshipBlueprint.ordinal))
    response = []
    for row in rows:
        _reconcile(row)
        response.append(view(row))
    db.commit()
    return response


async def prepare(
    db: Session, student: str, *, original_id: UUID | None = None, retry_id: UUID | None = None,
) -> CandidateView:
    lock_student(db, student, require_active_student=True)
    retry = owned_candidate(db, student, retry_id) if retry_id else None
    handoff = require_internship_eligibility(db, student)
    context = build_context(handoff)
    original_id = retry.original_id if retry else original_id
    original = owned_candidate(db, student, original_id) if original_id else None
    latest = _latest_round(db, student, handoff.result.attempt_id)
    reference = retry or original
    if reference:
        assert_current(reference, handoff)
        if round_consumed(db, reference):
            fail(409, "BLUEPRINT_ALREADY_USED")
        round_number = reference.round_number
    elif latest:
        round_number = latest.round_number + int(round_consumed(db, latest))
    else:
        round_number = 1
    alternative_to = None
    if original:
        assert_current(original, handoff)
        if original.ordinal != 1 or original.status != "verified":
            fail(409, "VERIFIED_ORIGINAL_REQUIRED")
        alternative_to = Blueprint.model_validate(original.content)
    ordinal = 2 if original else 1
    row = retry or db.scalar(select(InternshipBlueprint).where(
        InternshipBlueprint.student_id == student, InternshipBlueprint.baseline_attempt_id == handoff.result.attempt_id,
        InternshipBlueprint.ordinal == ordinal, InternshipBlueprint.round_number == round_number,
    ))
    token = uuid4()
    if row:
        assert_current(row, handoff)
        _reconcile(row)
        if row.status != "failed" or retry is None:
            response = view(row)
            db.commit()
            return response
    else:
        row = InternshipBlueprint(
            student_id=student, **bindings(handoff), ordinal=ordinal, round_number=round_number, original_id=original_id,
        )
        db.add(row)
    row.status = "generating"
    row.failure_code = None
    row.lease_token = token
    row.lease_until = now() + timedelta(seconds=GENERATION_TIMEOUT + 30)
    db.flush()
    candidate_id = row.id
    db.commit()

    failure = verified = None
    from app.services.internship_telemetry import mark_published, observe

    async with observe(db, None, token, "blueprint_generation", reference_id=candidate_id) as telemetry:
        try:
            verified = await generate_verified(context, alternative_to=alternative_to)
        except BlueprintFailure as exc:
            failure = exc
        telemetry.outcome = failure.code if failure else "validated"
    lock_student(db, student, require_active_student=True)
    row = owned_candidate(db, student, candidate_id)
    _reconcile(row)
    if row.lease_token == token:
        try:
            assert_current(row, require_internship_eligibility(db, student))
            if round_consumed(db, row):
                fail(409, "BLUEPRINT_ALREADY_USED")
        except HTTPException as exc:
            failure = BlueprintFailure(exc.detail["code"].lower())
        if failure:
            _failed(row, failure.code, failure.cycle, failure.attempts)
        else:
            row.status = "verified"
            row.lease_token = row.lease_until = None
            row.content = verified.blueprint.model_dump(mode="json")
            row.generation_metadata = [*row.generation_metadata, verified.generation_metadata]
            row.verification_metadata = verified.verification_metadata | {
                "review": verified.verification.model_dump(mode="json"),
            }
            row.verified_at = now()
            mark_published(db, token)
    response = view(row)
    db.commit()
    return response
