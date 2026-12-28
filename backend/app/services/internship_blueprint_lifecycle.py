"""Reserve, recover and publish student-owned verified blueprint candidates."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import InternshipBlueprint, InternshipWorkspace
from app.schemas.internship_blueprint import Blueprint, GeneratedBlueprint
from app.services.baseline_handoff import Handoff, current_handoff, require_internship_eligibility
from app.services.baseline_lifecycle import fail, now
from app.services.internship_blueprint import (
    BLUEPRINT_VERSION, GENERATION_TIMEOUT, BlueprintFailure, build_context, generate_verified, generic_project_title,
)
from app.services.internship_framework import FRAMEWORK_VERSION
from app.services.internship_verification import REVIEW_CONTRACT, checkpoint, recover
from app.services.onboarding_access import lock_student


logger = logging.getLogger(__name__)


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
    selectable: bool = True
    retryable: bool = False
    failure_kind: Literal["provider", "contract", "semantic", "interrupted"] | None = None


def view(row: InternshipBlueprint) -> CandidateView:
    code = row.failure_code or ""
    failure_kind = None
    if row.status == "failed":
        failure_kind = (
            "provider" if code.startswith("provider_") else
            "interrupted" if code == "generation_interrupted" else
            "semantic" if code.startswith("verification_") or code in {
                "generic_project_title", "generic_milestone", "duplicate_alternative", "incompatible_persistence",
            } else "contract"
        )
    return CandidateView(
        id=row.id, status=row.status, original_id=row.original_id,
        profile_revision_id=row.profile_revision_id, framework_version=row.framework_version,
        blueprint_version=row.blueprint_version, verified_at=row.verified_at.astimezone(timezone.utc) if row.verified_at else None,
        failure_code=row.failure_code, selectable=not (row.content and generic_project_title(row.content["title"])), retryable=row.status == "failed", failure_kind=failure_kind, blueprint=Blueprint.model_validate(row.content) if row.content else None,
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


def _matches_bindings(row: InternshipBlueprint, expected: dict) -> bool:
    return all(getattr(row, key) == value for key, value in expected.items())


def _failed(row: InternshipBlueprint, code: str, cycles: int = 0, attempts: tuple[dict, ...] = ()) -> None:
    row.status = "failed"
    row.failure_code = code
    row.lease_token = row.lease_until = None
    history = list(row.generation_metadata)
    marker = history.pop() if history and "pending_checkpoint" in history[-1] else {}
    row.generation_metadata = [*history, {
        "code": code, "cycles": cycles, "attempts": list(attempts),
        **({"checkpoint": marker["pending_checkpoint"], "operation": marker["operation"]} if marker else {}),
    }]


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


def _latest_round(db: Session, student: str, baseline_attempt_id: UUID) -> list[InternshipBlueprint]:
    latest = select(InternshipBlueprint.round_number).where(
        InternshipBlueprint.student_id == student, InternshipBlueprint.baseline_attempt_id == baseline_attempt_id,
        InternshipBlueprint.ordinal == 1,
    ).order_by(InternshipBlueprint.round_number.desc()).limit(1).scalar_subquery()
    return list(db.scalars(select(InternshipBlueprint).where(
        InternshipBlueprint.student_id == student, InternshipBlueprint.baseline_attempt_id == baseline_attempt_id,
        InternshipBlueprint.round_number == latest,
    ).order_by(InternshipBlueprint.ordinal)))


def _round_is_current(rows: list[InternshipBlueprint], handoff: Handoff) -> bool:
    # The original and its one alternative share a binding and are replaced as a round.
    expected = bindings(handoff)
    return bool(rows) and all(_matches_bindings(row, expected) for row in rows)


def _assert_current_round(row: InternshipBlueprint, rows: list[InternshipBlueprint], handoff: Handoff) -> None:
    if not any(item.id == row.id for item in rows) or not _round_is_current(rows, handoff):
        fail(409, "STALE_BLUEPRINT")


def assert_current(db: Session, row: InternshipBlueprint, handoff: Handoff) -> None:
    _assert_current_round(row, _latest_round(db, row.student_id, handoff.result.attempt_id), handoff)


def status(db: Session, student: str, candidate_id: UUID) -> CandidateView:
    lock_student(db, student, require_active_student=True)
    row = owned_candidate(db, student, candidate_id)
    _reconcile(row)
    response = view(row)
    db.commit()
    return response


def current_candidates(db: Session, student: str) -> list[CandidateView]:
    lock_student(db, student, require_active_student=True)
    handoff = current_handoff(db, student)
    rows = _latest_round(db, student, handoff.result.attempt_id)
    if not _round_is_current(rows, handoff) or round_consumed(db, rows[0]):
        db.commit()
        return []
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
        _assert_current_round(reference, latest, handoff)
        if round_consumed(db, reference):
            fail(409, "BLUEPRINT_ALREADY_USED")
        round_number = reference.round_number
    elif latest:
        round_number = latest[0].round_number + int(
            not _round_is_current(latest, handoff) or round_consumed(db, latest[0])
        )
    else:
        round_number = 1
    alternative_to = None
    if original:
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
        _reconcile(row)
        if row.status != "failed" or retry is None:
            if retry is not None:
                logger.info("Blueprint retry reused candidate=%s status=%s", row.id, row.status)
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
    candidate_id, expires = row.id, row.lease_until
    binding = {
        **bindings(handoff), "student": student, "candidate": candidate_id, "original": original_id,
        "round": round_number, "ordinal": ordinal, "review_contract": REVIEW_CONTRACT,
        "blueprint_schema": GeneratedBlueprint.model_json_schema(), "context": context.input,
        "original_content": alternative_to.model_dump(mode="json") if alternative_to else None,
    }
    history = list(row.generation_metadata)
    restored = recovery = None
    if retry is not None and history:
        restored, recovery = recover(history[-1].get("checkpoint"), binding, history[-1].get("operation"), now())
    db.commit()

    logger.info("Blueprint operation dispatched candidate=%s ordinal=%d retry=%s operation=%s",
                candidate_id, ordinal, retry is not None, token)
    failure = verified = None
    from app.services.internship_telemetry import mark_published, observe

    saved = None

    def save_checkpoint(proposal):
        nonlocal saved
        if saved == proposal:
            return
        saved = proposal
        marker = [{
            "pending_checkpoint": checkpoint(proposal, binding, token, now(), expires), "operation": str(token),
        }] if proposal else []
        db.execute(update(InternshipBlueprint).where(
            InternshipBlueprint.id == candidate_id, InternshipBlueprint.lease_token == token,
            InternshipBlueprint.lease_until > now(),
        ).values(generation_metadata=[*history, *marker]))
        db.commit()

    async with observe(db, None, token, "blueprint_generation", reference_id=candidate_id) as telemetry:
        try:
            verified = await generate_verified(context, alternative_to=alternative_to, restored=restored,
                                               save_checkpoint=save_checkpoint, recovery=recovery)
        except BlueprintFailure as exc:
            failure = exc
        telemetry.outcome = failure.code if failure else "validated"
        attempts = failure.attempts if failure else verified.generation_metadata["attempts"]
        if attempts:
            attempts[-1]["operation_provider_requests"] = len(telemetry.requests)
        logger.info("Blueprint operation finished candidate=%s operation=%s result=%s provider_requests=%d",
                    candidate_id, token, telemetry.outcome, len(telemetry.requests))
    lock_student(db, student, require_active_student=True)
    row = owned_candidate(db, student, candidate_id)
    _reconcile(row)
    if row.lease_token == token:
        try:
            assert_current(db, row, require_internship_eligibility(db, student))
            if round_consumed(db, row):
                fail(409, "BLUEPRINT_ALREADY_USED")
        except HTTPException as exc:
            metadata = verified.generation_metadata if verified else {}
            failure = BlueprintFailure(
                exc.detail["code"].lower(),
                failure.cycle if failure else metadata.get("cycle", 0),
                failure.attempts if failure else tuple(metadata.get("attempts", ())),
            )
        if failure:
            _failed(row, failure.code, failure.cycle, failure.attempts)
        else:
            row.status = "verified"
            row.lease_token = row.lease_until = None
            row.content = verified.blueprint.model_dump(mode="json")
            row.generation_metadata = [*history, verified.generation_metadata]
            row.verification_metadata = verified.verification_metadata | {
                "review": verified.verification.model_dump(mode="json"),
            }
            row.verified_at = now()
            mark_published(db, token)
    response = view(row)
    db.commit()
    return response
