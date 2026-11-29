"""Owner-scoped draft writes and atomic technical profile finalization."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    ApplicableSkillSnapshot, ApplicableSkillSnapshotEntry, AssessmentAttempt, ConfirmedTechnologyStack, Simulation,
    StudentProfile, TechnicalAdditionalInput, TechnicalProfileRevision, TechnicalSkillRating,
    TechnicalTechnologyPreference, TechnologyStackCandidate, TechnologyStackValidation,
)
from app.models.enums import SimulationStatus
from app.schemas.technical_onboarding import (
    AdditionalCreate, AdditionalSelection, AdditionalView, ApplicablePreview, ApplicableSkillView, CandidateCreate,
    CandidateView, Confirmation, DraftSelection, DraftView, FinalizedView, OnboardingStatus, RevisionView,
    SkillRatingsUpdate, TechnicalProfileView, TechnologyPreferencesUpdate, ValidationView,
)
from app.schemas.technology_stacks import StackPreferences, StackValidationRequest, TechnologyChoice, ValidationIssue
from app.services.onboarding_access import lock_student
from app.services.technical_domain_catalog import get_domain, get_role, is_valid_domain_role_pair
from app.services.technical_skill_catalogue import (
    SkillDefinition, SkillImportance, SkillSource, get_skill_rating_notice, list_skills_for_role,
)
from app.services.technology_catalogue import TECHNOLOGIES_BY_ID, resolve_technology, templates_for_role
from app.services.technology_stack_service import (
    assess_stack, assessment_identity, catalogue_versions, recommend_stacks, template_choices, validation_fingerprint,
)


RATING_VERSION = "preference-0-5-v1"


def error(status: int, code: str, message: str, **details):
    raise HTTPException(status, {"code": code, "message": message, **details})


def now() -> datetime:
    return datetime.now(timezone.utc)


def digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def owned_revision(db: Session, student_id: str, revision_id: UUID) -> TechnicalProfileRevision:
    revision = db.scalar(select(TechnicalProfileRevision).where(
        TechnicalProfileRevision.id == revision_id, TechnicalProfileRevision.student_id == student_id,
    ).execution_options(populate_existing=True))
    if revision is None:
        error(404, "REVISION_NOT_FOUND", "Technical profile revision not found.")
    return revision


def active_revision(db: Session, student_id: str, status: str) -> TechnicalProfileRevision | None:
    return db.scalar(select(TechnicalProfileRevision).where(
        TechnicalProfileRevision.student_id == student_id, TechnicalProfileRevision.status == status,
    ))


def draft_for_write(db: Session, student_id: str, revision_id: UUID, expected: datetime | None = None) -> TechnicalProfileRevision:
    lock_student(db, student_id, require_active_student=True)
    revision = owned_revision(db, student_id, revision_id)
    if revision.status != "draft":
        error(409, "IMMUTABLE_REVISION", "Only the active draft can be modified.")
    if expected is not None and revision.updated_at != expected:
        error(409, "STALE_DRAFT", "Reload the draft before applying changes.")
    verify_versions(revision)
    return revision


def versions_for(revision: TechnicalProfileRevision) -> dict[str, str]:
    return {name: getattr(revision, name) for name in type(catalogue_versions()).model_fields}


def verify_versions(revision: TechnicalProfileRevision) -> None:
    if versions_for(revision) != catalogue_versions().model_dump() or revision.rating_semantics_version != RATING_VERSION:
        error(409, "CATALOGUE_CHANGED", "Start a current-catalogue draft and revalidate its selections.")
    if not is_valid_domain_role_pair(revision.domain_id, revision.role_id):
        error(409, "ROLE_UNAVAILABLE", "The draft domain or role is no longer selectable.")


def create_draft(db: Session, student_id: str, payload: DraftSelection) -> TechnicalProfileRevision:
    if not is_valid_domain_role_pair(payload.domain_id, payload.role_id):
        error(422, "INVALID_DOMAIN_ROLE", "Select a canonical technical domain and an active role that belongs to it.")
    lock_student(db, student_id, require_active_student=True)
    profile = db.scalar(select(StudentProfile).where(StudentProfile.student_id == student_id))
    if profile is None:
        from app.services.intelligence_service import get_or_create_profile
        get_or_create_profile(db, student_id)
    domain, role = get_domain(payload.domain_id), get_role(payload.role_id)
    draft = active_revision(db, student_id, "draft")
    versions = catalogue_versions().model_dump()
    if draft:
        same_catalogue = versions_for(draft) == versions and draft.rating_semantics_version == RATING_VERSION
        if draft.domain_id == domain.id and draft.role_id == role.id and same_catalogue:
            return draft
        if payload.expected_version != draft.updated_at:
            error(409, "STALE_DRAFT", "Supply the current draft version when replacing a draft.")
        evidence = any(db.scalar(select(model.id).where(model.profile_revision_id == draft.id).limit(1)) for model in (
            TechnologyStackCandidate, TechnicalTechnologyPreference, TechnicalSkillRating, TechnicalAdditionalInput,
        ))
        if not evidence and same_catalogue:
            draft.domain_id, draft.role_id = domain.id, role.id
            draft.domain_label, draft.role_label = domain.name, role.name
            draft.updated_at = now()
            db.flush()
            return draft
        draft.status = "abandoned"
        draft.updated_at = now()
        db.flush()
    last = db.scalar(select(func.max(TechnicalProfileRevision.revision_number)).where(
        TechnicalProfileRevision.student_id == student_id,
    )) or 0
    revision = TechnicalProfileRevision(
        student_id=student_id, revision_number=last + 1, domain_id=domain.id, role_id=role.id,
        domain_label=domain.name, role_label=role.name, rating_semantics_version=RATING_VERSION, **versions,
    )
    db.add(revision)
    db.flush()
    return revision


def preferences_for(db: Session, revision: TechnicalProfileRevision) -> list[TechnicalTechnologyPreference]:
    return list(db.scalars(select(TechnicalTechnologyPreference).where(
        TechnicalTechnologyPreference.profile_revision_id == revision.id,
    ).order_by(TechnicalTechnologyPreference.created_at, TechnicalTechnologyPreference.id)))


def preference_snapshot(db: Session, revision: TechnicalProfileRevision) -> dict:
    rows = preferences_for(db, revision)
    return {
        "recognized": {row.technology_id: row.self_rating for row in rows if row.technology_id},
        "unresolved": {row.normalized_label: {"label": row.original_label, "self_rating": row.self_rating}
                       for row in rows if not row.technology_id},
    }


def ratings_for(db: Session, revision: TechnicalProfileRevision) -> dict[str, TechnicalSkillRating]:
    return {row.skill_id: row for row in db.scalars(select(TechnicalSkillRating).where(
        TechnicalSkillRating.profile_revision_id == revision.id,
    ))}


def additional_inputs(db: Session, revision: TechnicalProfileRevision) -> list[TechnicalAdditionalInput]:
    return list(db.scalars(select(TechnicalAdditionalInput).where(
        TechnicalAdditionalInput.profile_revision_id == revision.id,
    ).order_by(TechnicalAdditionalInput.created_at, TechnicalAdditionalInput.id)))


def candidate_for(db: Session, revision: TechnicalProfileRevision, candidate_id: UUID) -> TechnologyStackCandidate:
    candidate = db.scalar(select(TechnologyStackCandidate).where(
        TechnologyStackCandidate.id == candidate_id, TechnologyStackCandidate.profile_revision_id == revision.id,
    ).execution_options(populate_existing=True))
    if candidate is None:
        error(404, "CANDIDATE_NOT_FOUND", "Stack candidate not found.")
    return candidate


def candidates_for(db: Session, revision: TechnicalProfileRevision) -> list[TechnologyStackCandidate]:
    return list(db.scalars(select(TechnologyStackCandidate).where(
        TechnologyStackCandidate.profile_revision_id == revision.id,
    ).order_by(TechnologyStackCandidate.created_at.desc(), TechnologyStackCandidate.id.desc())))


def additional_for(db: Session, revision: TechnicalProfileRevision, input_id: UUID) -> TechnicalAdditionalInput:
    item = db.scalar(select(TechnicalAdditionalInput).where(
        TechnicalAdditionalInput.id == input_id, TechnicalAdditionalInput.profile_revision_id == revision.id,
    ).execution_options(populate_existing=True))
    if item is None:
        error(404, "INPUT_NOT_FOUND", "Additional input not found.")
    return item


def active_candidate(db: Session, revision: TechnicalProfileRevision) -> TechnologyStackCandidate | None:
    return db.scalar(select(TechnologyStackCandidate).where(
        TechnologyStackCandidate.profile_revision_id == revision.id, TechnologyStackCandidate.status == "submitted",
    ).order_by(TechnologyStackCandidate.created_at.desc(), TechnologyStackCandidate.id.desc()).limit(1))


def update_preferences(db: Session, revision: TechnicalProfileRevision, payload: TechnologyPreferencesUpdate) -> None:
    rows = {(row.technology_id, None if row.technology_id else row.normalized_label): row for row in preferences_for(db, revision)}
    seen = set()
    for label, rating in payload.preferences.items():
        technology = resolve_technology(label)
        if technology and not technology.active:
            error(422, "TECHNOLOGY_UNAVAILABLE", "This technology is inactive.")
        key = (technology.id, None) if technology else (None, label.casefold())
        if key in seen:
            error(422, "DUPLICATE_PREFERENCE", f"Technology preference {label!r} is repeated after alias resolution.")
        seen.add(key)
        row = rows.get(key)
        if row is None:
            row = TechnicalTechnologyPreference(
                profile_revision_id=revision.id, technology_id=key[0], normalized_label=key[1],
                original_label=label, resolution_status="recognized" if technology else "unresolved",
                rating_semantics_version=revision.rating_semantics_version,
            )
            db.add(row)
        row.self_rating = rating
    revision.updated_at = now()


def recommendation(db: Session, revision: TechnicalProfileRevision):
    verify_versions(revision)
    return recommend_stacks(StackPreferences(
        role_id=revision.role_id,
        preferences=current_preferences(preference_snapshot(db, revision)),
        skill_ratings={key: row.self_rating for key, row in ratings_for(db, revision).items() if row.skill_source == "ROLE_SPECIFIC"},
    ))


def current_preferences(snapshot: dict) -> dict[str, int]:
    return {key: value for key, value in snapshot["recognized"].items() if value is not None}


def stack_request(candidate: TechnologyStackCandidate) -> StackValidationRequest:
    return StackValidationRequest(
        role_id=candidate.role_id, domain_id=candidate.domain_id, explanation=candidate.explanation,
        technologies=candidate.submitted_choices, preferences=current_preferences(candidate.preference_snapshot),
    )


def bind_candidate(request: StackValidationRequest, snapshot: dict) -> str:
    assessment = assess_stack(request)
    return digest({
        "stack": validation_fingerprint(assessment.candidate, assessment.skills, request),
        "submitted": [choice.model_dump(mode="json") for choice in request.technologies],
        "preferences": snapshot,
    })


def create_candidate(db: Session, revision: TechnicalProfileRevision, payload: CandidateCreate) -> TechnologyStackCandidate:
    if bool(payload.template_id) == bool(payload.technologies):
        error(422, "STACK_SELECTION_REQUIRED", "Supply a recommended template ID or custom technology choices.")
    if payload.template_id:
        template = next((item for item in templates_for_role(revision.role_id) if item.id == payload.template_id), None)
        if template is None:
            error(422, "UNKNOWN_TEMPLATE", "The recommended stack is unavailable for this role.")
        choices = template_choices(template)
    else:
        choices = payload.technologies
    snapshot = preference_snapshot(db, revision)
    request = StackValidationRequest(
        role_id=revision.role_id, domain_id=revision.domain_id, technologies=choices,
        explanation=payload.explanation, preferences=current_preferences(snapshot),
    )
    assessment = assess_stack(request)
    fingerprint = bind_candidate(request, snapshot)
    previous = active_candidate(db, revision)
    if previous and previous.fingerprint == fingerprint and previous.template_id == payload.template_id:
        return previous
    if previous:
        previous.status = "superseded"
    candidate = TechnologyStackCandidate(
        profile_revision_id=revision.id, role_id=revision.role_id, domain_id=revision.domain_id,
        source="recommended" if payload.template_id else "custom", template_id=payload.template_id,
        submitted_choices=[item.model_dump(mode="json") for item in choices],
        normalized_choices=[item.model_dump(mode="json") for item in assessment.candidate.technologies],
        supporting_dependencies=list(assessment.result.supporting_prerequisites), preference_snapshot=snapshot,
        catalogue_versions=versions_for(revision), explanation=payload.explanation, fingerprint=fingerprint,
    )
    db.add(candidate)
    revision.updated_at = now()
    db.flush()
    return candidate


def latest_validation(db: Session, candidate: TechnologyStackCandidate) -> TechnologyStackValidation | None:
    return db.scalar(select(TechnologyStackValidation).where(
        TechnologyStackValidation.candidate_id == candidate.id,
    ).order_by(TechnologyStackValidation.validated_at.desc(), TechnologyStackValidation.id.desc()).limit(1))


def accepted_validation(row: TechnologyStackValidation | None) -> bool:
    return bool(row and row.overall_outcome == "ACCEPTED" and not row.deterministic_findings.get("stale_at_completion"))


def stale_candidate(db: Session, revision: TechnicalProfileRevision, candidate: TechnologyStackCandidate) -> bool:
    return (
        revision.status != "draft" or candidate.status != "submitted"
        or candidate.catalogue_versions != catalogue_versions().model_dump()
        or candidate.catalogue_versions != versions_for(revision)
        or candidate.preference_snapshot != preference_snapshot(db, revision)
        or candidate.fingerprint != bind_candidate(stack_request(candidate), candidate.preference_snapshot)
    )


def validation_view(result: TechnologyStackValidation, *, stale: bool) -> ValidationView:
    evidence = result.deterministic_findings
    return ValidationView(
        id=result.id, candidate_id=result.candidate_id, fingerprint=result.candidate_fingerprint, outcome=result.overall_outcome,
        contextual_state=result.contextual_state, stale=stale, issues=evidence.get("issues", []),
        missing_preferences=evidence.get("missing_preferences", []),
        suggested_correction=evidence.get("suggested_correction", []),
        explanation=(result.contextual_findings or {}).get("explanation"),
    )


def excluded(item: TechnicalAdditionalInput) -> bool:
    return bool((item.validation_evidence or {}).get("excluded"))


def additional_matches_candidate(item: TechnicalAdditionalInput, candidate: TechnologyStackCandidate) -> bool:
    evidence = item.validation_evidence or {}
    return evidence.get("candidate_fingerprint") == candidate.fingerprint and evidence.get("candidate_id") == str(candidate.id)


def additional_view(item: TechnicalAdditionalInput) -> AdditionalView:
    return AdditionalView(
        id=item.id, original_label=item.original_label, technology_id=item.technology_id, skill_id=item.skill_id,
        self_rating=item.self_rating, classification=item.classification, importance=item.importance,
        status=item.status, excluded=excluded(item), validated_at=item.validated_at,
        explanation=(item.validation_evidence or {}).get("explanation"),
    )


def additional_definition(item: TechnicalAdditionalInput, role_id: str, display_order: int) -> SkillDefinition:
    return SkillDefinition(
        id=item.skill_id, role_id=role_id, name=item.original_label,
        description=item.validation_evidence["description"], source=SkillSource.ADDITIONAL,
        importance=SkillImportance(item.importance), display_order=display_order,
    )


def included_definitions(db: Session, revision: TechnicalProfileRevision, candidate: TechnologyStackCandidate) -> tuple[SkillDefinition, ...]:
    return tuple(
        additional_definition(item, revision.role_id, index)
        for index, item in enumerate(additional_inputs(db, revision), 1)
        if item.status == "approved" and not excluded(item) and item.self_rating != 0
        and additional_matches_candidate(item, candidate)
    )


def update_skill_ratings(db: Session, revision: TechnicalProfileRevision, payload: SkillRatingsUpdate) -> None:
    skills = list_skills_for_role(revision.role_id)
    candidate = candidate_for(db, revision, payload.candidate_id) if payload.candidate_id else active_candidate(db, revision)
    if candidate and not stale_candidate(db, revision, candidate):
        validation = latest_validation(db, candidate)
        if accepted_validation(validation):
            result = assess_stack(stack_request(candidate), validated_additional=included_definitions(db, revision, candidate))
            skills = result.skills or skills
    by_id = {skill.id: skill for skill in skills}
    existing = ratings_for(db, revision)
    additional_by_skill = {item.skill_id: item for item in additional_inputs(db, revision) if item.status == "approved"}
    for skill_id, value in payload.ratings.items():
        skill = by_id.get(skill_id)
        if not skill:
            error(422, "SKILL_NOT_APPLICABLE", f"Skill {skill_id!r} is not applicable to this draft.")
        row = existing.get(skill_id)
        if value is None:
            if row:
                db.delete(row)
        elif row:
            row.self_rating = value
        else:
            db.add(TechnicalSkillRating(
                profile_revision_id=revision.id, skill_id=skill.id, skill_source=skill.source,
                self_rating=value, rating_semantics_version=revision.rating_semantics_version,
                skill_catalogue_version=revision.skill_catalogue_version,
            ))
        if skill_id in additional_by_skill:
            additional_by_skill[skill_id].self_rating = value
    revision.updated_at = now()


def submit_additional(db: Session, revision: TechnicalProfileRevision, payload: AdditionalCreate) -> TechnicalAdditionalInput:
    key = assessment_identity(payload.label)
    if not key:
        error(422, "INVALID_ADDITIONAL_LABEL", "Use a label with letters or numbers.")
    if any(item.normalized_label == key for item in additional_inputs(db, revision)):
        error(409, "DUPLICATE_ADDITIONAL_INPUT", "This normalized label already exists in this draft.")
    row = TechnicalAdditionalInput(
        profile_revision_id=revision.id, original_label=payload.label, normalized_label=key,
        self_rating=payload.self_rating, validation_evidence={"excluded": payload.self_rating == 0},
    )
    db.add(row)
    revision.updated_at = now()
    db.flush()
    return row


def set_exclusion(db: Session, revision: TechnicalProfileRevision, item: TechnicalAdditionalInput, payload: AdditionalSelection) -> None:
    if not payload.excluded and item.self_rating == 0:
        error(409, "UNWANTED_ADDITIONAL_SKILL", "An additional input rated 0 is excluded. Update the rating before including it.")
    item.validation_evidence = dict(item.validation_evidence or {}) | {"excluded": payload.excluded}
    revision.updated_at = now()


def preview(db: Session, revision: TechnicalProfileRevision, candidate: TechnologyStackCandidate) -> ApplicablePreview:
    verify_versions(revision)
    valid = latest_validation(db, candidate)
    obsolete = stale_candidate(db, revision, candidate)
    result = assess_stack(stack_request(candidate), validated_additional=included_definitions(db, revision, candidate))
    findings = list(result.result.issues)
    if obsolete:
        findings.append(ValidationIssue(code="STALE_CANDIDATE", detail="Submit a candidate using the current preferences and catalogue."))
    if not accepted_validation(valid):
        findings.append(ValidationIssue(code="VALIDATION_REQUIRED", detail="An accepted stack validation is required."))
    items = additional_inputs(db, revision)
    unresolved = [item.id for item in items if not excluded(item) and (
        item.status in {"pending", "unresolved", "rejected"} or
        item.classification in {"UNKNOWN_TECHNOLOGY", "IRRELEVANT_OR_CONFLICTING"} or
        (item.classification == "DISTINCT_ADDITIONAL_SKILL" and (
            item.status != "approved" or not additional_matches_candidate(item, candidate)
        ))
    )]
    saved = ratings_for(db, revision)
    links = {link.skill_id: link.technology_id for link in result.links}
    extra_ratings = {item.skill_id: item.self_rating for item in items if item.status == "approved"}
    values = []
    notices = []
    for order, skill in enumerate(result.skills or list_skills_for_role(revision.role_id), 1):
        row = saved.get(skill.id)
        rating = row.self_rating if row and row.skill_source == skill.source and row.skill_catalogue_version == revision.skill_catalogue_version else extra_ratings.get(skill.id)
        technology_id = links.get(skill.id)
        values.append(ApplicableSkillView(
            id=skill.id, name=skill.name, description=skill.description, active=skill.active, role_id=skill.role_id,
            display_order=order, source=skill.source, importance=skill.importance, assessment_weight=skill.assessment_weight,
            technology_id=technology_id, technology_label=TECHNOLOGIES_BY_ID[technology_id].name if technology_id else None,
            self_rating=rating, missing_rating=rating is None,
        ))
        if rating is not None:
            notice = get_skill_rating_notice(skill, rating)
            if notice:
                notices.append({"skill_id": skill.id, "notice": notice.value})
    missing = [item.id for item in values if item.missing_rating]
    conflicts = [item["skill_id"] for item in notices if item["notice"] == "MANDATORY_PREFERENCE_CONFLICT"]
    if conflicts:
        findings.append(ValidationIssue(
            code="MANDATORY_PREFERENCE_CONFLICT", detail="The selected role requires these skills. Reconsider the role or voluntarily update the ratings.",
            skill_ids=tuple(conflicts),
        ))
    token = digest({
        "revision": revision.id, "candidate": candidate.id, "validated": valid.id if valid else None,
        "fingerprint": candidate.fingerprint, "versions": versions_for(revision),
        "current_preferences": preference_snapshot(db, revision),
        "skills": [item.model_dump(mode="json") for item in values],
        "additional": [(item.id, item.status, excluded(item)) for item in items],
    })
    return ApplicablePreview(
        candidate_id=candidate.id, validation_id=valid.id if valid else None, fingerprint=candidate.fingerprint,
        preview_version=token, versions=catalogue_versions(), skills=values, missing_preferences=result.result.missing_preferences,
        missing_ratings=missing, unresolved_inputs=unresolved, issues=findings, notices=notices, capacity_valid=result.result.capacity_valid,
        ready=not (findings or result.result.missing_preferences or missing or unresolved) and result.result.capacity_valid is True,
    )


def draft_view(db: Session, revision: TechnicalProfileRevision) -> DraftView:
    candidates = candidates_for(db, revision)
    stale = {item.id: stale_candidate(db, revision, item) for item in candidates}
    validations = db.scalars(select(TechnologyStackValidation).join(
        TechnologyStackCandidate, TechnologyStackValidation.candidate_id == TechnologyStackCandidate.id,
    ).where(TechnologyStackCandidate.profile_revision_id == revision.id).order_by(
        TechnologyStackValidation.validated_at.desc(), TechnologyStackValidation.id.desc(),
    ))
    return DraftView(
        revision=RevisionView.model_validate(revision), preferences=preferences_for(db, revision),
        ratings={key: value.self_rating for key, value in ratings_for(db, revision).items()},
        candidates=[CandidateView.model_validate(item, from_attributes=True) for item in candidates],
        validations=[validation_view(item, stale=stale[item.candidate_id]) for item in validations],
        additional_inputs=[additional_view(item) for item in additional_inputs(db, revision)],
    )


def finalized_view(db: Session, revision: TechnicalProfileRevision) -> FinalizedView:
    confirmed = db.scalar(select(ConfirmedTechnologyStack).where(ConfirmedTechnologyStack.profile_revision_id == revision.id))
    snapshot = db.scalar(select(ApplicableSkillSnapshot).where(
        ApplicableSkillSnapshot.profile_revision_id == revision.id, ApplicableSkillSnapshot.confirmed_stack_id == confirmed.id,
    ).order_by(ApplicableSkillSnapshot.created_at, ApplicableSkillSnapshot.id).limit(1))
    baseline_completed = db.scalar(select(AssessmentAttempt.id).where(
        AssessmentAttempt.profile_revision_id == revision.id, AssessmentAttempt.record_format == "baseline_v2",
        AssessmentAttempt.status == "finalized",
    ).limit(1)) is not None
    return FinalizedView(
        revision=RevisionView.model_validate(revision), confirmed_stack_id=confirmed.id, candidate_id=confirmed.candidate_id,
        validation_id=confirmed.validation_id, fingerprint=confirmed.candidate_fingerprint, snapshot_id=snapshot.id,
        baseline_assessment_required=not baseline_completed,
        skills=[ApplicableSkillView(
            id=item.skill_id, name=item.name, description=item.description, role_id=item.role_id, active=True,
            display_order=item.display_order, source=item.skill_source, importance=item.importance,
            assessment_weight=item.assessment_weight, technology_id=item.technology_id, technology_label=item.technology_label,
            self_rating=item.self_rating, missing_rating=item.self_rating is None,
        ) for item in snapshot.skills],
    )


def profile_view(db: Session, student_id: str) -> TechnicalProfileView:
    current = active_revision(db, student_id, "finalized")
    draft = active_revision(db, student_id, "draft")
    return TechnicalProfileView(
        finalized=finalized_view(db, current) if current else None,
        draft=RevisionView.model_validate(draft) if draft else None,
    )


def personal_complete(db: Session, student_id: str) -> bool:
    profile = db.scalar(select(StudentProfile).where(StudentProfile.student_id == student_id))
    return bool(profile and profile.full_name and profile.career_goal)


def onboarding_status(db: Session, student_id: str) -> OnboardingStatus:
    current = active_revision(db, student_id, "finalized")
    draft = active_revision(db, student_id, "draft")
    requirements = []
    baseline_complete = False
    if current:
        from app.services.baseline_lifecycle import reconcile_pending_for_student

        baseline_complete = reconcile_pending_for_student(db, student_id, current.id)
    if not personal_complete(db, student_id):
        requirements.append("PERSONAL_PROFILE_INCOMPLETE")
    if not draft:
        requirements.append(
            "BASELINE_COMPLETED" if baseline_complete else "BASELINE_ASSESSMENT_REQUIRED" if current else "TECHNICAL_PROFILE_NOT_STARTED",
        )
    elif versions_for(draft) != catalogue_versions().model_dump() or draft.rating_semantics_version != RATING_VERSION:
        requirements.append("CATALOGUE_CHANGED")
    elif candidate := active_candidate(db, draft):
        result = preview(db, draft, candidate)
        if result.missing_preferences:
            requirements.append("TECHNOLOGY_PREFERENCES_INCOMPLETE")
        if any(issue.code == "capacity_conflict" for issue in result.issues):
            requirements.append("ASSESSMENT_SCOPE_CAPACITY_CONFLICT")
        if any(issue.code == "MANDATORY_PREFERENCE_CONFLICT" for issue in result.issues):
            requirements.append("MANDATORY_PREFERENCE_CONFLICT")
        if result.unresolved_inputs:
            requirements.append("ADDITIONAL_SKILL_VALIDATION_PENDING")
        valid = latest_validation(db, candidate)
        if valid and valid.overall_outcome in ("REJECTED", "MODIFICATION_REQUIRED"):
            requirements.append("STACK_MODIFICATION_REQUIRED")
        elif not accepted_validation(valid) or stale_candidate(db, draft, candidate):
            requirements.append("STACK_VALIDATION_REQUIRED")
        if result.missing_ratings:
            requirements.append("APPLICABLE_SKILL_RATINGS_INCOMPLETE")
        if result.ready and not requirements:
            requirements.append("READY_FOR_PROFILE_CONFIRMATION")
    else:
        requirements.append("STACK_SELECTION_REQUIRED")
    return OnboardingStatus(
        state="TECHNICAL_PROFILE_FINALIZED" if current and not draft and requirements == ["BASELINE_ASSESSMENT_REQUIRED"]
        else requirements[0] if requirements else "TECHNICAL_PROFILE_DRAFT_IN_PROGRESS",
        requirements=requirements, draft_id=draft.id if draft else None,
        finalized_revision_id=current.id if current else None, baseline_assessment_required=current is not None and not baseline_complete,
    )


def finalize(db: Session, student_id: str, revision_id: UUID, payload: Confirmation) -> FinalizedView:
    lock_student(db, student_id, require_active_student=True)
    revision = owned_revision(db, student_id, revision_id)
    candidate = candidate_for(db, revision, payload.candidate_id)
    valid = db.scalar(select(TechnologyStackValidation).where(
        TechnologyStackValidation.id == payload.validation_id, TechnologyStackValidation.candidate_id == candidate.id,
    ))
    if valid is None:
        error(404, "VALIDATION_NOT_FOUND", "Validation record not found for this candidate.")
    if revision.status in {"finalized", "superseded"}:
        persisted = finalized_view(db, revision)
        snapshot = db.get(ApplicableSkillSnapshot, persisted.snapshot_id)
        if (persisted.candidate_id, persisted.validation_id, persisted.fingerprint, snapshot.catalogue_versions.get("confirmation_scope")) == (
            payload.candidate_id, payload.validation_id, payload.fingerprint, payload.preview_version,
        ):
            return persisted
        error(409, "CONFIRMATION_CONFLICT", "This revision already has a different confirmed scope.")
    if revision.status != "draft":
        error(409, "IMMUTABLE_REVISION", "Only the active draft can be finalized.")
    if not personal_complete(db, student_id):
        error(409, "PERSONAL_PROFILE_INCOMPLETE", "Complete the personal profile before finalizing.")
    if db.scalar(select(Simulation.id).where(
        Simulation.student_id == student_id, Simulation.status.in_((SimulationStatus.NOT_STARTED, SimulationStatus.IN_PROGRESS)),
    ).limit(1)):
        error(409, "ACTIVE_INTERNSHIP", "The draft may be prepared while an internship is active. Finalization requires that internship to end.")
    if db.scalar(select(AssessmentAttempt.id).where(
        AssessmentAttempt.student_id == student_id, AssessmentAttempt.record_format == "baseline_v2",
        AssessmentAttempt.status.not_in(("finalized", "cancelled")),
    ).limit(1)):
        error(409, "ACTIVE_BASELINE", "A baseline attempt is active.")
    result = preview(db, revision, candidate)
    if (result.validation_id, result.fingerprint, result.preview_version) != (payload.validation_id, payload.fingerprint, payload.preview_version):
        error(409, "STALE_CONFIRMATION", "Reload and explicitly confirm the current applicable skill preview.")
    if not result.ready or not accepted_validation(valid) or valid.candidate_fingerprint != candidate.fingerprint:
        error(409, "PROFILE_NOT_READY", "Resolve the remaining requirements before confirmation.",
              issues=[issue.model_dump(mode="json") for issue in result.issues],
              missing_preferences=result.missing_preferences, missing_ratings=result.missing_ratings,
              unresolved_inputs=[str(input_id) for input_id in result.unresolved_inputs])
    confirmed = ConfirmedTechnologyStack(
        profile_revision_id=revision.id, candidate_id=candidate.id, validation_id=valid.id,
        candidate_fingerprint=candidate.fingerprint, confirmed_at=now(),
    )
    db.add(confirmed)
    db.flush()
    snapshot = ApplicableSkillSnapshot(
        profile_revision_id=revision.id, confirmed_stack_id=confirmed.id, role_id=revision.role_id, snapshot_version="1",
        catalogue_versions=versions_for(revision) | {"confirmation_scope": result.preview_version},
    )
    db.add(snapshot)
    db.flush()
    for skill in result.skills:
        db.add(ApplicableSkillSnapshotEntry(
            snapshot_id=snapshot.id, role_id=skill.role_id, skill_id=skill.id, name=skill.name,
            description=skill.description, skill_source=skill.source, importance=skill.importance,
            assessment_weight=skill.assessment_weight, self_rating=skill.self_rating, display_order=skill.display_order,
            technology_id=skill.technology_id, technology_label=skill.technology_label,
        ))
    old = active_revision(db, student_id, "finalized")
    if old:
        old.status = "superseded"
        old.updated_at = now()
        db.flush()
    revision.status = "finalized"
    revision.finalized_at = revision.updated_at = now()
    db.flush()
    return finalized_view(db, revision)
