"""Versioned stack-first onboarding using the existing profile/snapshot tables."""

from datetime import timezone
from sqlalchemy import select
from sqlalchemy.orm import undefer

from app.models import (
    ApplicableSkillSnapshot, ApplicableSkillSnapshotEntry, AssessmentAttempt, ConfirmedTechnologyStack,
    InternshipWorkspace, StudentProfile, TechnicalSkillRating, TechnologyStackCandidate, TechnologyStackValidation,
)
from app.schemas.stack_first_onboarding import RATING_SCALE, StackReview
from app.schemas.technical_onboarding import DraftSelection, FinalizedView
from app.services import technical_onboarding as profiles
from app.services.onboarding_access import has_active_internship, lock_student
from app.services.simulation_capabilities import STACK_FIRST
from app.services.stack_first_review import ReviewUnavailable, career_review, custom_review, popular_scope
from app.services.technical_domain_catalog import list_roles_for_domain
from app.services.technical_skill_catalogue import SkillImportance, resolve_assessment_weight
from app.services.technology_stack_service import catalogue_versions


def profile_for(db, student):
    return db.scalar(select(StudentProfile).options(undefer(StudentProfile.career_goal_review))
                     .where(StudentProfile.student_id == student).execution_options(populate_existing=True))


def approved_goal(profile) -> bool:
    if not profile or not (profile.full_name or "").strip() or not (profile.career_goal or "").strip():
        return False
    review = profile.career_goal_review or {}
    return review.get("status") == "approved" and review.get("goal_digest") == profiles.digest(profile.career_goal)


def require_goal(db, student):
    profile = profile_for(db, student)
    if not approved_goal(profile):
        profiles.error(409, "CAREER_GOAL_APPROVAL_REQUIRED", "Save and validate a career goal first.", field="career_goal")
    return profile.career_goal_review["goal_digest"]


def provider_failure(exc):
    configuration_help = {
        "PROVIDER_AUTHENTICATION_FAILED": "AI validation credentials were rejected. Contact the application administrator.",
        "PROVIDER_MODEL_UNAVAILABLE": "The configured AI model is unavailable. Contact the application administrator.",
        "PROVIDER_CONFIGURATION_ERROR": "AI validation configuration needs attention. Contact the application administrator.",
    }
    message = configuration_help.get(exc.code, "AI validation is temporarily unavailable. Retry the review.")
    if exc.code == "PROVIDER_QUOTA_EXHAUSTED":
        message = "AI validation has reached its service quota. Retry after quota is restored."
    profiles.error(503, exc.code, message, retryable=exc.code not in configuration_help)


async def validate_goal(db, student):
    lock_student(db, student, require_active_student=True)
    profile = profile_for(db, student)
    if not profile or not (profile.full_name or "").strip():
        profiles.error(422, "FULL_NAME_REQUIRED", "Save your full name before reviewing your goal.", field="full_name")
    goal = profile.career_goal if profile else None
    if not goal or not goal.strip():
        profiles.error(422, "CAREER_GOAL_REQUIRED", "Enter a career goal.", field="career_goal")
    fingerprint = profiles.digest(goal)
    existing = profile.career_goal_review or {}
    if existing.get("goal_digest") == fingerprint:
        return {key: existing.get(key) for key in ("status", "feedback", "reason")}
    db.commit()
    try:
        review = await career_review(goal)
    except ReviewUnavailable as exc:
        provider_failure(exc)
    lock_student(db, student, require_active_student=True)
    profile = profile_for(db, student)
    if profile.career_goal != goal:
        profiles.error(409, "STALE_CAREER_GOAL", "The goal changed while it was being reviewed.", field="career_goal")
    existing = profile.career_goal_review or {}
    if existing.get("goal_digest") != fingerprint:
        profile.career_goal_review = review.model_dump(mode="json") | {"goal_digest": fingerprint}
    return {key: profile.career_goal_review.get(key) for key in ("status", "feedback", "reason")}


def guard_changes(db, student, *, finalizing=False):
    lock_student(db, student, require_active_student=True)
    if finalizing and has_active_internship(db, student):
        profiles.error(409, "ACTIVE_INTERNSHIP", "Technical configuration is locked during an active internship.")
    if db.scalar(select(AssessmentAttempt.id).where(
        AssessmentAttempt.student_id == student, AssessmentAttempt.record_format == "baseline_v2",
        AssessmentAttempt.status.not_in(("finalized", "cancelled")),
    ).limit(1)):
        profiles.error(409, "ACTIVE_BASELINE", "Finish or cancel the current baseline before changing the technical configuration.")


def version(revision):
    return revision.updated_at.astimezone(timezone.utc).isoformat()


def select_domain(db, student, domain, expected_version=None):
    guard_changes(db, student)
    require_goal(db, student)
    roles = list_roles_for_domain(domain)
    if not roles:
        profiles.error(422, "UNSUPPORTED_DOMAIN", "Select a supported technical domain.", field="domain_id")
    draft = profiles.active_revision(db, student, "draft")
    if (draft and draft.domain_id == domain and draft.rating_semantics_version == STACK_FIRST
            and profiles.versions_for(draft) == catalogue_versions().model_dump()):
        return draft
    if draft and draft.rating_semantics_version == STACK_FIRST and version(draft) != expected_version:
        profiles.error(409, "STALE_DRAFT", "Reload the current domain before replacing it.", field="domain_id")
    return profiles.create_draft(db, student, DraftSelection(
        domain_id=domain, role_id=roles[0].id, expected_version=draft.updated_at if draft else None,
    ), rating_version=STACK_FIRST)


def current_draft(db, student, expected_version):
    draft = profiles.active_revision(db, student, "draft")
    if not draft or draft.rating_semantics_version != STACK_FIRST:
        profiles.error(409, "DOMAIN_SELECTION_REQUIRED", "Select a supported domain first.", field="domain_id")
    if version(draft) != expected_version or profiles.versions_for(draft) != catalogue_versions().model_dump():
        profiles.error(409, "STALE_DRAFT", "Reload the technical configuration and try again.")
    return draft


def confirmed_for(db, draft):
    return db.scalar(select(ConfirmedTechnologyStack).where(ConfirmedTechnologyStack.profile_revision_id == draft.id))


def candidate_state(db, draft):
    candidate = profiles.active_candidate(db, draft)
    if not candidate:
        return {}
    validation = profiles.latest_validation(db, candidate)
    confirmed = confirmed_for(db, draft)
    return {
        "candidate_id": candidate.id, "validation_id": validation.id, "status": "accepted",
        "feedback": validation.deterministic_findings["feedback"], "technologies": candidate.normalized_choices,
        "skills": validation.deterministic_findings["skills"], "confirmed": confirmed is not None,
        "ratings": {key: row.self_rating for key, row in profiles.ratings_for(db, draft).items()},
    }


def draft_state(db, draft):
    state = candidate_state(db, draft)
    return {"revision_id": draft.id, "domain_id": draft.domain_id, "role_id": draft.role_id if state else None,
            "expected_version": version(draft), **state}


def status(db, student):
    profile = profile_for(db, student)
    review = (profile.career_goal_review or {}) if profile else {}
    draft = profiles.active_revision(db, student, "draft")
    finalized = profiles.active_revision(db, student, "finalized")
    active = has_active_internship(db, student)
    current_draft = draft_state(db, draft) if draft and draft.rating_semantics_version == STACK_FIRST else None
    current_profile = profiles.finalized_view(db, finalized) if finalized else None
    draft_stale = bool(current_draft and profiles.versions_for(draft) != catalogue_versions().model_dump())
    requires_update = bool(finalized and (finalized.rating_semantics_version != STACK_FIRST
                            or profiles.versions_for(finalized) != catalogue_versions().model_dump()))
    if active:
        next_action = "resume_internship"
    elif not approved_goal(profile):
        next_action = "validate_career_goal"
    elif draft_stale:
        next_action = "select_domain"
    elif current_draft:
        if "candidate_id" not in current_draft:
            next_action = "select_stack"
        elif not current_draft["confirmed"]:
            next_action = "confirm_stack"
        elif not current_draft["ratings"]:
            next_action = "rate_skills"
        else:
            next_action = "finalize_profile"
    elif current_profile and not requires_update:
        next_action = "prepare_baseline" if current_profile.baseline_assessment_required else "check_internship_eligibility"
    else:
        next_action = "select_domain"
    pending_result = None
    if next_action == "check_internship_eligibility":
        completed = db.execute(select(AssessmentAttempt.id, AssessmentAttempt.results_continued_at).where(
            AssessmentAttempt.student_id == student, AssessmentAttempt.profile_revision_id == finalized.id,
            AssessmentAttempt.record_format == "baseline_v2", AssessmentAttempt.status == "finalized",
        ).order_by(AssessmentAttempt.completed_at.desc(), AssessmentAttempt.id.desc()).limit(1)).first()
        if completed and completed.results_continued_at is None and not db.scalar(select(InternshipWorkspace.id).where(
            InternshipWorkspace.student_id == student, InternshipWorkspace.baseline_attempt_id == completed.id,
        ).limit(1)):
            pending_result = completed.id
    return {
        "career_goal_review": {key: review.get(key) for key in ("status", "feedback", "reason")} if review else None,
        "goal_approved": approved_goal(profile), "active_internship": active, "next_action": next_action,
        "pending_baseline_result_id": pending_result,
        "draft": current_draft, "draft_stale": draft_stale, "finalized": current_profile, "re_onboarding_required": requires_update,
        "rating_scale": [{"value": value, "label": label, "description": description}
                         for value, label, description in RATING_SCALE],
    }


async def select_stack(db, student, payload):
    guard_changes(db, student)
    goal_digest = require_goal(db, student)
    draft = current_draft(db, student, payload.expected_version)
    domain, draft_id = draft.domain_id, draft.id
    request_fingerprint = profiles.digest([domain, payload.template_id, payload.description])
    previous = profiles.active_candidate(db, draft)
    if previous and previous.preference_snapshot.get("request_fingerprint") == request_fingerprint:
        return draft_state(db, draft)
    if payload.template_id:
        template = next((item for item in popular_scope(domain) if item["id"] == payload.template_id), None)
        if not template:
            profiles.error(422, "STACK_DOMAIN_MISMATCH", "Choose a popular stack for your selected domain.", field="template_id")
        role = template["role_id"]
        choices, skills = template["technologies"], template["skills"]
        review = StackReview(status="accepted", role_id=role, feedback="This popular stack is prevalidated.")
    else:
        db.commit()
        try:
            review, choices, skills = await custom_review(domain, payload.description)
        except ReviewUnavailable as exc:
            provider_failure(exc)
        guard_changes(db, student)
        if require_goal(db, student) != goal_digest:
            profiles.error(409, "STALE_CAREER_GOAL", "The career goal changed during stack review.")
        draft = current_draft(db, student, payload.expected_version)
        if draft.id != draft_id:
            profiles.error(409, "STALE_DRAFT", "The selected domain changed during stack review.")
        if review.status != "accepted":
            return {"domain_id": domain, "expected_version": version(draft), "field": "description",
                    **review.model_dump(mode="json", exclude={"role_id", "skills", "technologies", "revision_cause"})}
        role = review.role_id
    if draft.role_id != role or previous:
        draft.status = "abandoned"
        db.flush()
        draft = profiles.create_draft(db, student, DraftSelection(domain_id=domain, role_id=role), rating_version=STACK_FIRST)
    candidate = TechnologyStackCandidate(
        profile_revision_id=draft.id, domain_id=domain, role_id=role,
        source="recommended" if payload.template_id else "custom", template_id=payload.template_id,
        submitted_choices=[{"technology": item["technology_label"], "purposes": item["purposes"]} for item in choices],
        normalized_choices=choices, supporting_dependencies=[],
        preference_snapshot={"request_fingerprint": request_fingerprint},
        catalogue_versions=profiles.versions_for(draft), explanation=payload.description,
        fingerprint=profiles.digest([domain, role, choices, skills]),
    )
    db.add(candidate)
    db.flush()
    contextual = not payload.template_id
    db.add(TechnologyStackValidation(
        candidate_id=candidate.id, candidate_fingerprint=candidate.fingerprint, deterministic_passed=True,
        deterministic_findings={"skills": skills, "feedback": review.feedback}, contextual_state="COMPLETED" if contextual else "NOT_REQUIRED",
        contextual_outcome="ACCEPTED" if contextual else None,
        contextual_findings=review.model_dump(mode="json") if contextual else None, overall_outcome="ACCEPTED",
        validation_schema_version=STACK_FIRST,
    ))
    draft.updated_at = profiles.now()
    db.flush()
    return draft_state(db, draft)


def bound_candidate(db, student, payload, *, finalizing=False):
    guard_changes(db, student, finalizing=finalizing)
    require_goal(db, student)
    draft = current_draft(db, student, payload.expected_version)
    candidate = profiles.active_candidate(db, draft)
    validation = profiles.latest_validation(db, candidate) if candidate else None
    if (not validation or validation.overall_outcome != "ACCEPTED" or validation.validation_schema_version != STACK_FIRST
            or (candidate.id, validation.id) != (payload.candidate_id, payload.validation_id)):
        profiles.error(409, "STACK_APPROVAL_REQUIRED", "Confirm the current approved stack and skill list.", field="stack")
    return draft, candidate, validation


def confirm_stack(db, student, payload):
    draft, candidate, validation = bound_candidate(db, student, payload)
    if not confirmed_for(db, draft):
        db.add(ConfirmedTechnologyStack(profile_revision_id=draft.id, candidate_id=candidate.id,
                                        validation_id=validation.id, candidate_fingerprint=candidate.fingerprint))
        db.flush()
    return draft_state(db, draft)


def save_ratings(db, student, payload):
    draft, _, validation = bound_candidate(db, student, payload)
    if not confirmed_for(db, draft):
        profiles.error(409, "STACK_CONFIRMATION_REQUIRED", "Confirm the approved stack before rating its skills.", field="stack")
    approved = {skill["id"] for skill in validation.deterministic_findings["skills"]}
    provided = {entry.skill_id: entry.rating for entry in payload.ratings}
    if provided.keys() != approved:
        profiles.error(422, "RATING_SCOPE_MISMATCH", "Rate every approved skill exactly once.", field="ratings",
                       missing=sorted(approved - provided.keys()), unapproved=sorted(provided.keys() - approved))
    existing = profiles.ratings_for(db, draft)
    if provided != {key: row.self_rating for key, row in existing.items()}:
        for skill, rating in provided.items():
            if skill in existing:
                existing[skill].self_rating = rating
            else:
                db.add(TechnicalSkillRating(
                    profile_revision_id=draft.id, skill_id=skill, skill_source="STACK_SPECIFIC", self_rating=rating,
                    rating_semantics_version=STACK_FIRST, skill_catalogue_version=draft.skill_catalogue_version,
                ))
        draft.updated_at = profiles.now()
        db.flush()
    return draft_state(db, draft)


def finalize(db, student, payload) -> FinalizedView:
    lock_student(db, student, require_active_student=True)
    prior = profiles.active_revision(db, student, "finalized")
    if prior and not profiles.active_revision(db, student, "draft") and prior.rating_semantics_version == STACK_FIRST:
        persisted = profiles.finalized_view(db, prior)
        if (persisted.candidate_id, persisted.validation_id) == (payload.candidate_id, payload.validation_id):
            require_goal(db, student)
            return persisted
    draft, candidate, validation = bound_candidate(db, student, payload, finalizing=True)
    confirmed = confirmed_for(db, draft)
    skills = validation.deterministic_findings["skills"]
    ratings = profiles.ratings_for(db, draft)
    if not confirmed or set(ratings) != {skill["id"] for skill in skills} or any(not 1 <= row.self_rating <= 5 for row in ratings.values()):
        profiles.error(409, "RATINGS_REQUIRED", "Confirm the stack and rate every approved skill.", field="ratings")
    snapshot = ApplicableSkillSnapshot(
        profile_revision_id=draft.id, confirmed_stack_id=confirmed.id, role_id=draft.role_id,
        snapshot_version="1", catalogue_versions=profiles.versions_for(draft),
    )
    db.add(snapshot)
    db.flush()
    technology_labels = {item["technology_id"]: item["technology_label"] for item in candidate.normalized_choices}
    for order, skill in enumerate(skills, 1):
        db.add(ApplicableSkillSnapshotEntry(
            snapshot_id=snapshot.id, role_id=draft.role_id, skill_id=skill["id"], name=skill["name"],
            description=skill["description"], skill_source="STACK_SPECIFIC", importance=skill["importance"],
            assessment_weight=resolve_assessment_weight(SkillImportance(skill["importance"])), display_order=order,
            self_rating=ratings[skill["id"]].self_rating, technology_id=skill["technology_id"],
            technology_label=technology_labels[skill["technology_id"]],
        ))
    if prior:
        prior.status = "superseded"
        prior.updated_at = profiles.now()
        db.flush()
    draft.status = "finalized"
    draft.finalized_at = draft.updated_at = profiles.now()
    db.flush()
    return profiles.finalized_view(db, draft)
