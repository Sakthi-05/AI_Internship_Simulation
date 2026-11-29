"""Persist stack and additional input decisions without holding locks during AI calls."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.models import TechnicalAdditionalInput, TechnologyStackValidation
from app.schemas.technical_onboarding import AdditionalSelection
from app.schemas.technology_stacks import SkillInputKind, StackValidationRequest
from app.services import technology_stack_validation as contextual
from app.services import technical_onboarding as onboarding
from app.services.onboarding_access import lock_student
from app.services.technical_skill_catalogue import SkillDefinition, SkillImportance, SkillSource, list_skills_for_role
from app.services.technology_catalogue import resolve_technology
from app.services.technology_stack_service import assess_stack, assessment_identity


def provider_error(exc: contextual.RecoverableStackReviewError):
    onboarding.error(503, exc.state.value, str(exc), retryable=True)


async def validate_candidate(db: Session, student_id: str, revision_id: UUID, candidate_id: UUID, expected_version):
    revision = onboarding.draft_for_write(db, student_id, revision_id, expected_version)
    candidate = onboarding.candidate_for(db, revision, candidate_id)
    if onboarding.stale_candidate(db, revision, candidate):
        onboarding.error(409, "STALE_CANDIDATE", "Submit a candidate using the current preferences and catalogue.")
    latest = onboarding.latest_validation(db, candidate)
    if onboarding.accepted_validation(latest):
        return onboarding.validation_view(latest, stale=False)
    captured_fingerprint = candidate.fingerprint
    request = onboarding.stack_request(candidate)
    db.commit()

    failure = None
    try:
        result = await contextual.validate_stack(request)
    except contextual.RecoverableStackReviewError as exc:
        failure = exc
        assessment = assess_stack(request)
        findings = assessment.result.model_dump(mode="json")

    lock_student(db, student_id, require_active_student=True)
    revision = onboarding.owned_revision(db, student_id, revision_id)
    candidate = onboarding.candidate_for(db, revision, candidate_id)
    if candidate.fingerprint != captured_fingerprint:
        onboarding.error(409, "STALE_CANDIDATE", "The candidate evidence changed. Revalidate a new candidate.")
    stale = onboarding.stale_candidate(db, revision, candidate)
    latest = onboarding.latest_validation(db, candidate)
    if not stale and onboarding.accepted_validation(latest):
        return onboarding.validation_view(latest, stale=False)
    if failure:
        db.add(TechnologyStackValidation(
            candidate_id=candidate_id, candidate_fingerprint=captured_fingerprint,
            deterministic_passed=not findings["issues"] and not findings["missing_preferences"],
            deterministic_findings=findings, contextual_state=failure.state.value,
            provider_failure={"code": failure.state.value, "retryable": True}, validation_schema_version="1",
        ))
        db.commit()
        provider_error(failure)
    if result.candidate.domain_id != candidate.domain_id or result.candidate.role_id != candidate.role_id:
        onboarding.error(409, "STACK_CONTEXT_MISMATCH", "Stack validation context no longer matches the draft.")
    deterministic = result.deterministic.model_dump(mode="json")
    deterministic["suggested_correction"] = [item.model_dump(mode="json") for item in result.suggested_correction]
    if stale:
        deterministic["stale_at_completion"] = True
    review = result.contextual.review
    contextual_findings = review.model_dump(mode="json") if review else None
    row = TechnologyStackValidation(
        candidate_id=candidate_id, candidate_fingerprint=captured_fingerprint, overall_outcome=result.status.value,
        deterministic_passed=not result.deterministic.issues and not result.deterministic.missing_preferences,
        deterministic_findings=deterministic, contextual_state=result.contextual.state.value,
        contextual_outcome=review.status.value if review else None, contextual_findings=contextual_findings,
        model_identifier=result.contextual.model_identifier, validation_schema_version="1",
    )
    db.add(row)
    db.flush()
    return onboarding.validation_view(row, stale=stale)


def stack_for_additional(db: Session, revision):
    candidate = onboarding.active_candidate(db, revision)
    if candidate is None or onboarding.stale_candidate(db, revision, candidate):
        return None
    validation = onboarding.latest_validation(db, candidate)
    return candidate if onboarding.accepted_validation(validation) else None


def record_input(item: TechnicalAdditionalInput, *, kind: str, status: str, explanation: str, evidence: dict | None = None) -> None:
    item.classification = kind
    item.status = status
    item.importance = None
    item.validated_at = onboarding.now()
    item.validation_evidence = {"excluded": onboarding.excluded(item), "explanation": explanation, **(evidence or {})}


async def validate_additional(db: Session, student_id: str, revision_id: UUID, input_id: UUID, expected_version):
    revision = onboarding.draft_for_write(db, student_id, revision_id, expected_version)
    item = onboarding.additional_for(db, revision, input_id)
    candidate = stack_for_additional(db, revision)
    if item.status == "approved" and candidate and onboarding.additional_matches_candidate(item, candidate):
        return onboarding.additional_view(item)
    role_skills = list_skills_for_role(revision.role_id)
    matched = next((skill for skill in role_skills if item.normalized_label in (
        assessment_identity(skill.name), assessment_identity(skill.id),
    )), None)
    if matched:
        item.technology_id = None
        item.skill_id = matched.id
        record_input(item, kind="ROLE_SKILL", status="advisory",
                     explanation="This skill already exists in the role. Update that skill's rating explicitly.")
    else:
        technology = resolve_technology(item.original_label)
        request = onboarding.stack_request(candidate) if candidate else None
        assessment = assess_stack(request, validated_additional=onboarding.included_definitions(db, revision, candidate)) if candidate else None
        linked = next((link for link in assessment.links if technology and link.technology_id == technology.id), None) if assessment else None
        matched_skill = next((skill for skill in assessment.skills if skill.source == SkillSource.STACK_SPECIFIC and
                              item.normalized_label in (assessment_identity(skill.name), assessment_identity(skill.id))), None) if assessment else None
        if linked or matched_skill:
            item.skill_id = linked.skill_id if linked else matched_skill.id
            item.technology_id = technology.id if technology else next(
                link.technology_id for link in assessment.links if link.skill_id == item.skill_id
            )
            record_input(item, kind="STACK_SKILL", status="advisory", explanation="This skill is already assessed through the selected stack.")
        elif technology:
            item.skill_id = None
            item.technology_id = technology.id
            selected = bool(assessment and any(entry.technology_id == technology.id for entry in assessment.candidate.technologies))
            record_input(item, kind="SUPPORTING_TECHNOLOGY" if selected else "TECHNOLOGY_ALIAS", status="advisory",
                         explanation="Matches a canonical technology. Technology choices and ratings must be updated explicitly.")
        elif not candidate:
            onboarding.error(409, "STACK_VALIDATION_REQUIRED", "Validate a current stack before reviewing a distinct input.")
        else:
            revision_version = revision.updated_at
            candidate_id, fingerprint = candidate.id, candidate.fingerprint
            label = item.original_label
            db.commit()
            try:
                review, model_identifier = await contextual.review_context(
                    request, assessment, [label],
                )
            except contextual.RecoverableStackReviewError as exc:
                revision = onboarding.draft_for_write(db, student_id, revision_id, revision_version)
                item = onboarding.additional_for(db, revision, input_id)
                item.skill_id = item.technology_id = None
                record_input(item, kind="UNKNOWN_TECHNOLOGY", status="unresolved",
                             explanation="The input could not be reviewed. Retry or exclude it.",
                             evidence={"provider_failure": exc.state.value})
                revision.updated_at = onboarding.now()
                db.commit()
                provider_error(exc)
            revision = onboarding.draft_for_write(db, student_id, revision_id, revision_version)
            item = onboarding.additional_for(db, revision, input_id)
            candidate = onboarding.candidate_for(db, revision, candidate_id)
            if candidate.fingerprint != fingerprint or onboarding.stale_candidate(db, revision, candidate):
                onboarding.error(409, "STALE_CANDIDATE", "The stack changed while the input was being reviewed.")
            item.skill_id = item.technology_id = None
            matches = [finding for finding in review.additional_skill_suggestions
                       if assessment_identity(finding.name) == item.normalized_label]
            finding = matches[0] if len(matches) == 1 else None
            if review.status != "ACCEPTED" or review.missing_requirements or review.feasibility_concerns or not finding:
                record_input(item, kind="UNKNOWN_TECHNOLOGY", status="unresolved",
                             explanation="The provider could not confirm this input. Clarify or exclude it.")
            else:
                kind = finding.kind
                reference = finding.reference_id
                known_skills = {skill.id: skill for skill in assessment.skills}
                if kind in (SkillInputKind.ROLE_SKILL, SkillInputKind.STACK_SKILL):
                    actual = known_skills.get(reference)
                    expected = SkillSource.ROLE_SPECIFIC if kind == SkillInputKind.ROLE_SKILL else SkillSource.STACK_SPECIFIC
                    if not actual or actual.source != expected:
                        onboarding.error(503, "INVALID_RESPONSE", "The input review returned an invalid canonical skill.", retryable=True)
                    item.skill_id = reference
                if kind in (SkillInputKind.TECHNOLOGY_ALIAS, SkillInputKind.SUPPORTING_TECHNOLOGY):
                    tech = resolve_technology(reference) if reference else None
                    if not tech or tech.id != reference:
                        onboarding.error(503, "INVALID_RESPONSE", "The input review returned an invalid technology.", retryable=True)
                    item.technology_id = tech.id
                status = "rejected" if kind == SkillInputKind.IRRELEVANT_OR_CONFLICTING else "advisory"
                if kind == SkillInputKind.UNKNOWN_TECHNOLOGY:
                    status = "unresolved"
                record_input(item, kind=kind.value, status=status, explanation=finding.explanation, evidence={
                    "candidate_fingerprint": fingerprint, "candidate_id": str(candidate.id),
                    "proposed_importance": finding.suggested_importance,
                    "description": finding.explanation, "model_identifier": model_identifier, "validation_schema_version": "1",
                })
    revision.updated_at = onboarding.now()
    db.flush()
    return onboarding.additional_view(item)


def change_scope(db: Session, revision, item: TechnicalAdditionalInput, payload: AdditionalSelection) -> None:
    if "self_rating" in payload.model_fields_set:
        item.self_rating = payload.self_rating
        stored = onboarding.ratings_for(db, revision).get(item.skill_id)
        if stored and item.status == "approved":
            if payload.self_rating is None:
                db.delete(stored)
            else:
                stored.self_rating = payload.self_rating
    if not payload.excluded and item.classification == "DISTINCT_ADDITIONAL_SKILL":
        candidate = stack_for_additional(db, revision)
        evidence = item.validation_evidence or {}
        if not candidate or not onboarding.additional_matches_candidate(item, candidate):
            onboarding.error(409, "ADDITIONAL_VALIDATION_STALE", "Review this input against the current validated stack.")
        importance = evidence.get("proposed_importance")
        if importance is None or item.status not in {"advisory", "approved"}:
            onboarding.error(409, "ADDITIONAL_APPROVAL_REQUIRED", "A distinct skill requires a supported importance classification.")
        skill_id = f"{revision.role_id}_additional_{onboarding.digest(item.normalized_label)}"
        proposed = SkillDefinition(
            id=skill_id, role_id=revision.role_id, name=item.original_label, description=evidence["description"],
            source=SkillSource.ADDITIONAL, importance=SkillImportance(importance), display_order=1,
        )
        existing = tuple(skill for skill in onboarding.included_definitions(db, revision, candidate) if skill.id != skill_id)
        result = assess_stack(onboarding.stack_request(candidate), validated_additional=(*existing, proposed))
        if result.result.issues:
            onboarding.error(409, "INVALID_ADDITIONAL_SCOPE", "The skill conflicts with applicable catalogue requirements.",
                             issues=[issue.model_dump(mode="json") for issue in result.result.issues])
        item.skill_id, item.status, item.importance = skill_id, "approved", importance
    onboarding.set_exclusion(db, revision, item, payload)
