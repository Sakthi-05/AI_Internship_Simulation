"""Versioned Phase 1 technical profiles, stack evidence and skill snapshots."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text,
    UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class TechnicalProfileRevision(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "technical_profile_revisions"

    student_id: Mapped[str] = mapped_column(String(100), ForeignKey("student_profiles.student_id"), nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    domain_id: Mapped[str] = mapped_column(String(80), nullable=False)
    role_id: Mapped[str] = mapped_column(String(100), nullable=False)
    domain_label: Mapped[str] = mapped_column(String(150), nullable=False)
    role_label: Mapped[str] = mapped_column(String(150), nullable=False)
    catalogue_version: Mapped[str] = mapped_column(String(40), nullable=False)
    skill_catalogue_version: Mapped[str] = mapped_column(String(40), nullable=False)
    technology_catalogue_version: Mapped[str] = mapped_column(String(40), nullable=False)
    rating_semantics_version: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), server_default="draft", nullable=False)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile = relationship("StudentProfile")
    __table_args__ = (
        UniqueConstraint("student_id", "revision_number", name="uq_technical_revision_number"),
        UniqueConstraint("id", "student_id", name="uq_technical_revision_owner"),
        UniqueConstraint("id", "rating_semantics_version", name="uq_technical_revision_rating_version"),
        UniqueConstraint("id", "role_id", name="uq_technical_revision_role"),
        UniqueConstraint("id", "domain_id", "role_id", name="uq_technical_revision_selection"),
        CheckConstraint("revision_number > 0", name="ck_technical_revision_number"),
        CheckConstraint(
            "(status IN ('draft', 'abandoned') AND finalized_at IS NULL) OR "
            "(status IN ('finalized', 'superseded') AND finalized_at IS NOT NULL AND finalized_at >= created_at)",
            name="ck_technical_revision_lifecycle",
        ),
        Index("uq_technical_revision_current", "student_id", unique=True, postgresql_where=text("status = 'finalized'")),
        Index("uq_technical_revision_draft", "student_id", unique=True, postgresql_where=text("status = 'draft'")),
    )


class TechnicalTechnologyPreference(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "technical_technology_preferences"

    profile_revision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    technology_id: Mapped[str | None] = mapped_column(String(120))
    original_label: Mapped[str | None] = mapped_column(String(200))
    normalized_label: Mapped[str | None] = mapped_column(String(200))
    self_rating: Mapped[int | None] = mapped_column(Integer)
    rating_semantics_version: Mapped[str] = mapped_column(String(40), nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(20), nullable=False)

    revision = relationship("TechnicalProfileRevision")
    __table_args__ = (
        ForeignKeyConstraint(
            ["profile_revision_id", "rating_semantics_version"],
            ["technical_profile_revisions.id", "technical_profile_revisions.rating_semantics_version"],
            name="fk_technology_preference_revision",
        ),
        UniqueConstraint("profile_revision_id", "technology_id", name="uq_technology_preference_canonical"),
        Index(
            "uq_technology_preference_unresolved", "profile_revision_id", "normalized_label", unique=True,
            postgresql_where=text("technology_id IS NULL"),
        ),
        CheckConstraint("self_rating BETWEEN 0 AND 5", name="ck_technology_preference_rating"),
        CheckConstraint(
            "(resolution_status = 'recognized' AND technology_id IS NOT NULL) OR "
            "(resolution_status = 'unresolved' AND technology_id IS NULL AND "
            "original_label IS NOT NULL AND normalized_label IS NOT NULL)",
            name="ck_technology_preference_resolution",
        ),
    )


class TechnicalSkillRating(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "technical_skill_ratings"

    profile_revision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    skill_id: Mapped[str] = mapped_column(String(180), nullable=False)
    skill_source: Mapped[str] = mapped_column(String(20), nullable=False)
    self_rating: Mapped[int] = mapped_column(Integer, nullable=False)
    rating_semantics_version: Mapped[str] = mapped_column(String(40), nullable=False)
    skill_catalogue_version: Mapped[str] = mapped_column(String(40), nullable=False)

    revision = relationship("TechnicalProfileRevision")
    __table_args__ = (
        ForeignKeyConstraint(
            ["profile_revision_id", "rating_semantics_version"],
            ["technical_profile_revisions.id", "technical_profile_revisions.rating_semantics_version"],
            name="fk_technical_skill_rating_revision",
        ),
        UniqueConstraint("profile_revision_id", "skill_id", name="uq_technical_skill_rating"),
        CheckConstraint("self_rating BETWEEN 0 AND 5", name="ck_technical_skill_rating_range"),
        CheckConstraint("skill_source IN ('ROLE_SPECIFIC', 'STACK_SPECIFIC', 'ADDITIONAL')", name="ck_technical_skill_rating_source"),
    )


class TechnologyStackCandidate(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "technology_stack_candidates"

    profile_revision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    domain_id: Mapped[str] = mapped_column(String(80), nullable=False)
    role_id: Mapped[str] = mapped_column(String(100), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    template_id: Mapped[str | None] = mapped_column(String(120))
    submitted_choices: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    normalized_choices: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    supporting_dependencies: Mapped[list[Any]] = mapped_column(JSONB, nullable=False)
    preference_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    catalogue_versions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), server_default="submitted", nullable=False)

    revision = relationship("TechnicalProfileRevision")
    __table_args__ = (
        ForeignKeyConstraint(
            ["profile_revision_id", "domain_id", "role_id"],
            ["technical_profile_revisions.id", "technical_profile_revisions.domain_id", "technical_profile_revisions.role_id"],
            name="fk_stack_candidate_revision_selection",
        ),
        UniqueConstraint("id", "profile_revision_id", name="uq_stack_candidate_revision"),
        UniqueConstraint("id", "fingerprint", name="uq_stack_candidate_fingerprint"),
        Index("ix_stack_candidate_history", "profile_revision_id", "created_at"),
        CheckConstraint(
            "(source = 'recommended' AND template_id IS NOT NULL) OR (source = 'custom' AND template_id IS NULL)",
            name="ck_stack_candidate_source",
        ),
        CheckConstraint("status IN ('submitted', 'superseded', 'withdrawn')", name="ck_stack_candidate_status"),
        CheckConstraint("fingerprint ~ '^[0-9a-f]{64}$'", name="ck_stack_candidate_fingerprint"),
        CheckConstraint(
            "jsonb_typeof(submitted_choices) = 'array' AND jsonb_typeof(normalized_choices) = 'array' AND "
            "jsonb_typeof(supporting_dependencies) = 'array' AND jsonb_typeof(preference_snapshot) = 'object' AND "
            "jsonb_typeof(catalogue_versions) = 'object'", name="ck_stack_candidate_json_shape",
        ),
    )


class TechnologyStackValidation(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "technology_stack_validations"

    candidate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    candidate_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    deterministic_passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    deterministic_findings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    contextual_state: Mapped[str] = mapped_column(String(30), nullable=False)
    contextual_outcome: Mapped[str | None] = mapped_column(String(30))
    overall_outcome: Mapped[str | None] = mapped_column(String(30))
    contextual_findings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    provider_failure: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    model_identifier: Mapped[str | None] = mapped_column(String(120))
    validation_schema_version: Mapped[str | None] = mapped_column(String(40))
    validated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    candidate = relationship("TechnologyStackCandidate")
    __table_args__ = (
        ForeignKeyConstraint(
            ["candidate_id", "candidate_fingerprint"], ["technology_stack_candidates.id", "technology_stack_candidates.fingerprint"],
            name="fk_stack_validation_exact_candidate",
        ),
        UniqueConstraint("id", "candidate_id", "candidate_fingerprint", "overall_outcome", name="uq_stack_validation_confirmation"),
        Index("ix_stack_validation_history", "candidate_id", "validated_at"),
        CheckConstraint(
            "contextual_state IN ('NOT_REQUIRED', 'NOT_RUN', 'COMPLETED', 'INCONCLUSIVE', "
            "'PROVIDER_UNAVAILABLE', 'TIMEOUT', 'INVALID_RESPONSE')", name="ck_stack_validation_context_state",
        ),
        CheckConstraint(
            "overall_outcome IN ('ACCEPTED', 'MODIFICATION_REQUIRED', 'REJECTED', 'CLARIFICATION_REQUIRED') AND "
            "(contextual_outcome IS NULL OR contextual_outcome IN "
            "('ACCEPTED', 'MODIFICATION_REQUIRED', 'REJECTED', 'CLARIFICATION_REQUIRED'))",
            name="ck_stack_validation_outcome",
        ),
        CheckConstraint(
            "(contextual_state IN ('PROVIDER_UNAVAILABLE', 'TIMEOUT', 'INVALID_RESPONSE') AND "
            "overall_outcome IS NULL AND contextual_outcome IS NULL AND jsonb_typeof(provider_failure) IS NOT DISTINCT FROM 'object') OR "
            "(contextual_state IN ('NOT_REQUIRED', 'NOT_RUN', 'COMPLETED', 'INCONCLUSIVE') AND "
            "overall_outcome IS NOT NULL AND provider_failure IS NULL)",
            name="ck_stack_validation_provider_state",
        ),
        CheckConstraint(
            "overall_outcome IS DISTINCT FROM 'ACCEPTED' OR (deterministic_passed AND "
            "(contextual_state = 'NOT_REQUIRED' OR "
            "(contextual_state = 'COMPLETED' AND contextual_outcome IS NOT DISTINCT FROM 'ACCEPTED')))",
            name="ck_stack_validation_approval",
        ),
        CheckConstraint(
            "(contextual_state IN ('COMPLETED', 'INCONCLUSIVE') AND jsonb_typeof(contextual_findings) IS NOT DISTINCT FROM 'object' AND contextual_outcome IS NOT NULL) OR "
            "(contextual_state NOT IN ('COMPLETED', 'INCONCLUSIVE') AND contextual_outcome IS NULL)",
            name="ck_stack_validation_review_evidence",
        ),
    )


class ConfirmedTechnologyStack(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "confirmed_technology_stacks"

    profile_revision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    candidate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    validation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    candidate_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    validation_outcome: Mapped[str] = mapped_column(String(30), server_default="ACCEPTED", nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    candidate = relationship("TechnologyStackCandidate", viewonly=True)
    validation = relationship("TechnologyStackValidation")
    __table_args__ = (
        ForeignKeyConstraint(
            ["candidate_id", "profile_revision_id"], ["technology_stack_candidates.id", "technology_stack_candidates.profile_revision_id"],
            name="fk_confirmed_stack_owned_candidate",
        ),
        ForeignKeyConstraint(
            ["validation_id", "candidate_id", "candidate_fingerprint", "validation_outcome"],
            ["technology_stack_validations.id", "technology_stack_validations.candidate_id",
             "technology_stack_validations.candidate_fingerprint", "technology_stack_validations.overall_outcome"],
            name="fk_confirmed_stack_successful_validation",
        ),
        UniqueConstraint("profile_revision_id", name="uq_confirmed_stack_revision"),
        UniqueConstraint("id", "profile_revision_id", name="uq_confirmed_stack_owner"),
        CheckConstraint("validation_outcome = 'ACCEPTED'", name="ck_confirmed_stack_accepted"),
    )


class TechnicalAdditionalInput(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "technical_additional_inputs"

    profile_revision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("technical_profile_revisions.id"), nullable=False)
    original_label: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_label: Mapped[str] = mapped_column(String(200), nullable=False)
    technology_id: Mapped[str | None] = mapped_column(String(120))
    skill_id: Mapped[str | None] = mapped_column(String(180))
    classification: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), server_default="pending", nullable=False)
    self_rating: Mapped[int | None] = mapped_column(Integer)
    importance: Mapped[str | None] = mapped_column(String(20))
    validation_evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    revision = relationship("TechnicalProfileRevision")
    __table_args__ = (
        Index("ix_additional_input_history", "profile_revision_id", "created_at"),
        Index("uq_approved_additional_skill", "profile_revision_id", "skill_id", unique=True,
              postgresql_where=text("status = 'approved'")),
        Index("uq_approved_additional_label", "profile_revision_id", "normalized_label", unique=True,
              postgresql_where=text("status = 'approved'")),
        CheckConstraint("self_rating BETWEEN 0 AND 5", name="ck_additional_input_rating"),
        CheckConstraint("importance IN ('CRITICAL', 'INTERMEDIATE', 'OPTIONAL')", name="ck_additional_input_importance"),
        CheckConstraint(
            "classification IN ('TECHNOLOGY_ALIAS', 'ROLE_SKILL', 'STACK_SKILL', 'DISTINCT_ADDITIONAL_SKILL', "
            "'SUPPORTING_TECHNOLOGY', 'UNKNOWN_TECHNOLOGY', 'IRRELEVANT_OR_CONFLICTING')",
            name="ck_additional_input_classification",
        ),
        CheckConstraint("status IN ('pending', 'advisory', 'approved', 'rejected', 'unresolved')", name="ck_additional_input_status"),
        CheckConstraint(
            "status <> 'approved' OR (classification IS NOT DISTINCT FROM 'DISTINCT_ADDITIONAL_SKILL' AND "
            "skill_id IS NOT NULL AND importance IS NOT NULL AND validated_at IS NOT NULL AND "
            "jsonb_typeof(validation_evidence) IS NOT DISTINCT FROM 'object')",
            name="ck_additional_input_approval",
        ),
    )


class ApplicableSkillSnapshot(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "applicable_skill_snapshots"

    profile_revision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    confirmed_stack_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role_id: Mapped[str] = mapped_column(String(100), nullable=False)
    snapshot_version: Mapped[str] = mapped_column(String(40), nullable=False)
    catalogue_versions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    revision = relationship("TechnicalProfileRevision", viewonly=True)
    confirmed_stack = relationship("ConfirmedTechnologyStack")
    skills = relationship("ApplicableSkillSnapshotEntry", order_by="ApplicableSkillSnapshotEntry.display_order")
    __table_args__ = (
        ForeignKeyConstraint(
            ["confirmed_stack_id", "profile_revision_id"], ["confirmed_technology_stacks.id", "confirmed_technology_stacks.profile_revision_id"],
            name="fk_skill_snapshot_owned_stack",
        ),
        ForeignKeyConstraint(
            ["profile_revision_id", "role_id"], ["technical_profile_revisions.id", "technical_profile_revisions.role_id"],
            name="fk_skill_snapshot_revision_role",
        ),
        UniqueConstraint("id", "profile_revision_id", name="uq_skill_snapshot_profile_owner"),
        UniqueConstraint("id", "role_id", name="uq_skill_snapshot_role"),
        Index("ix_skill_snapshot_history", "profile_revision_id", "created_at"),
        CheckConstraint("jsonb_typeof(catalogue_versions) = 'object'", name="ck_skill_snapshot_versions"),
    )


class ApplicableSkillSnapshotEntry(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "applicable_skill_snapshot_entries"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role_id: Mapped[str] = mapped_column(String(100), nullable=False)
    skill_id: Mapped[str] = mapped_column(String(180), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    skill_source: Mapped[str] = mapped_column(String(20), nullable=False)
    importance: Mapped[str] = mapped_column(String(20), nullable=False)
    assessment_weight: Mapped[int] = mapped_column(Integer, nullable=False)
    technology_id: Mapped[str | None] = mapped_column(String(120))
    technology_label: Mapped[str | None] = mapped_column(String(150))
    self_rating: Mapped[int | None] = mapped_column(Integer)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_id", "role_id"], ["applicable_skill_snapshots.id", "applicable_skill_snapshots.role_id"],
            name="fk_snapshot_entry_role",
        ),
        UniqueConstraint("snapshot_id", "skill_id", name="uq_snapshot_skill_identity"),
        UniqueConstraint("snapshot_id", "display_order", name="uq_snapshot_skill_order"),
        CheckConstraint("display_order > 0", name="ck_snapshot_skill_order"),
        CheckConstraint("self_rating BETWEEN 0 AND 5", name="ck_snapshot_skill_rating"),
        CheckConstraint("skill_source IN ('ROLE_SPECIFIC', 'STACK_SPECIFIC', 'ADDITIONAL')", name="ck_snapshot_skill_source"),
        CheckConstraint(
            "(importance = 'CRITICAL' AND assessment_weight = 3) OR "
            "(importance = 'INTERMEDIATE' AND assessment_weight = 2) OR "
            "(importance = 'OPTIONAL' AND assessment_weight = 1)", name="ck_snapshot_skill_weight",
        ),
        CheckConstraint(
            "(technology_id IS NULL AND technology_label IS NULL AND skill_source <> 'STACK_SPECIFIC') OR "
            "(technology_id IS NOT NULL AND technology_label IS NOT NULL)", name="ck_snapshot_skill_technology",
        ),
    )
