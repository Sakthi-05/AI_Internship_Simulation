"""Skill catalog, student skills, and the baseline assessment question bank."""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, Float, ForeignKey, ForeignKeyConstraint, Index,
    Integer, Numeric, String, Text, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


BASELINE_ACTIVE_STATES = ("generation_pending", "generating", "generation_failed", "ready", "started", "submitted")
_ACTIVE_BASELINE_SQL = "record_format = 'baseline_v2' AND status IN (" + ", ".join(
    f"'{state}'" for state in BASELINE_ACTIVE_STATES
) + ")"


class Skill(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "skills"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="technical")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (Index("ix_skills_name", "name", unique=True),)


class StudentSkill(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "student_skills"

    student_id: Mapped[str] = mapped_column(String(100), nullable=False)
    skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("skills.id", ondelete="CASCADE"), nullable=False
    )
    self_rating: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    skill = relationship("Skill")

    __table_args__ = (
        UniqueConstraint("student_id", "skill_id", name="uq_student_skills_student_skill"),
        Index("ix_student_skills_student_id", "student_id"),
    )


class AssessmentQuestion(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "assessment_questions"

    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    competency: Mapped[str] = mapped_column(String(80), nullable=False)
    question_type: Mapped[str] = mapped_column(String(30), nullable=False, default="mcq")
    options: Mapped[List[Dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    correct_option: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    rubric_keywords: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    difficulty: Mapped[str] = mapped_column(String(30), nullable=False, default="intermediate")
    domain: Mapped[str] = mapped_column(String(80), nullable=False, default="software")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (Index("ix_assessment_questions_competency", "competency"),)


class AssessmentAttempt(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "assessment_attempts"

    student_id: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="in_progress")
    question_ids: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    overall_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    competencies: Mapped[Dict[str, float]] = mapped_column(JSONB, nullable=False, default=dict)
    generation_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB, nullable=True, default=dict, server_default=text("'{}'::jsonb")
    )
    # Private, immutable per-attempt question and completion snapshot. Student
    # serializers intentionally never include this column.
    assessment_snapshot: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    results_continued_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    record_format: Mapped[str] = mapped_column(String(20), server_default="legacy", nullable=False)
    profile_revision_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    skill_snapshot_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    assessment_spec_version: Mapped[Optional[str]] = mapped_column(String(40))
    scoring_spec_version: Mapped[Optional[str]] = mapped_column(String(40))
    deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    submission_reason: Mapped[Optional[str]] = mapped_column(String(20))
    failure_info: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB)
    raw_correct_count: Mapped[Optional[int]] = mapped_column(Integer)
    raw_question_count: Mapped[Optional[int]] = mapped_column(Integer)
    weighted_earned: Mapped[Optional[int]] = mapped_column(Integer)
    weighted_maximum: Mapped[Optional[int]] = mapped_column(Integer)
    weighted_percentage: Mapped[Optional[Decimal]] = mapped_column(Numeric(7, 4))
    foundational_correct: Mapped[Optional[int]] = mapped_column(Integer)
    application_correct: Mapped[Optional[int]] = mapped_column(Integer)
    analytical_correct: Mapped[Optional[int]] = mapped_column(Integer)
    initial_difficulty: Mapped[Optional[str]] = mapped_column(String(20))

    answers = relationship("AssessmentAnswer", back_populates="attempt", cascade="all, delete-orphan")
    profile_revision = relationship("TechnicalProfileRevision", viewonly=True)
    skill_snapshot = relationship("ApplicableSkillSnapshot", viewonly=True)

    __table_args__ = (
        Index("ix_assessment_attempts_student_id", "student_id"),
        Index("uq_active_baseline_v2_attempt", "student_id", unique=True, postgresql_where=text(_ACTIVE_BASELINE_SQL)),
        Index(
            "ix_baseline_v2_attempt_history", "student_id", text("completed_at DESC"),
            postgresql_where=text("record_format = 'baseline_v2' AND status = 'finalized'"),
        ),
        UniqueConstraint("id", "record_format", name="uq_assessment_attempt_format"),
        ForeignKeyConstraint(
            ["profile_revision_id", "student_id"], ["technical_profile_revisions.id", "technical_profile_revisions.student_id"],
            name="fk_assessment_attempt_owned_revision",
        ),
        ForeignKeyConstraint(
            ["skill_snapshot_id", "profile_revision_id"], ["applicable_skill_snapshots.id", "applicable_skill_snapshots.profile_revision_id"],
            name="fk_assessment_attempt_owned_snapshot",
        ),
        CheckConstraint(
            "(record_format = 'legacy' AND profile_revision_id IS NULL AND skill_snapshot_id IS NULL AND started_at IS NOT NULL) OR "
            "(record_format = 'baseline_v2' AND profile_revision_id IS NOT NULL AND skill_snapshot_id IS NOT NULL "
            "AND assessment_spec_version IS NOT NULL AND scoring_spec_version IS NOT NULL AND "
            "status IN ('generation_pending', 'generating', 'generation_failed', 'ready', 'started', 'submitted', 'finalized', 'cancelled'))",
            name="ck_assessment_attempt_format",
        ),
        CheckConstraint(
            "record_format = 'legacy' OR ("
            "((started_at IS NULL AND deadline_at IS NULL) OR "
            "(started_at IS NOT NULL AND deadline_at IS NOT NULL AND started_at >= created_at "
            "AND deadline_at = started_at + interval '30 minutes')) AND "
            "(status NOT IN ('generation_pending', 'generating', 'generation_failed', 'ready') OR started_at IS NULL) AND "
            "(status NOT IN ('started', 'submitted', 'finalized') OR started_at IS NOT NULL) AND "
            "(status NOT IN ('ready', 'started', 'submitted', 'finalized') OR "
            "(CASE WHEN jsonb_typeof(assessment_snapshot -> 'questions') = 'array' "
            "THEN jsonb_array_length(assessment_snapshot -> 'questions') = 24 ELSE false END)) AND "
            "((status IN ('submitted', 'finalized') AND submitted_at IS NOT NULL AND started_at IS NOT NULL AND "
            "submitted_at >= started_at AND submission_reason IS NOT NULL AND submission_reason IN ('early', 'expired') AND "
            "((submission_reason = 'early' AND submitted_at < deadline_at) OR "
            "(submission_reason = 'expired' AND submitted_at >= deadline_at))) OR "
            "(status NOT IN ('submitted', 'finalized') AND submitted_at IS NULL AND submission_reason IS NULL)) AND "
            "((status = 'finalized' AND completed_at IS NOT NULL AND completed_at >= submitted_at) OR "
            "(status <> 'finalized' AND completed_at IS NULL)))",
            name="ck_assessment_attempt_v2_lifecycle",
        ),
        CheckConstraint(
            "record_format = 'legacy' OR (status = 'finalized' AND "
            "(raw_question_count = 24 AND raw_correct_count BETWEEN 0 AND raw_question_count AND "
            "weighted_maximum BETWEEN 1 AND 72 AND weighted_earned BETWEEN 0 AND weighted_maximum AND "
            "weighted_percentage BETWEEN 0 AND 100 AND foundational_correct BETWEEN 0 AND 24 AND "
            "application_correct BETWEEN 0 AND 24 AND analytical_correct BETWEEN 0 AND 24 AND "
            "(assessment_spec_version IN ('baseline-v2.2', 'baseline-v2.3') OR "
            "(foundational_correct <= 12 AND application_correct <= 8 AND analytical_correct <= 4)) AND "
            "raw_correct_count = foundational_correct + application_correct + analytical_correct AND "
            "initial_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')) IS TRUE) OR "
            "(status <> 'finalized' AND raw_question_count IS NULL AND raw_correct_count IS NULL AND "
            "weighted_maximum IS NULL AND weighted_earned IS NULL AND weighted_percentage IS NULL AND "
            "foundational_correct IS NULL AND application_correct IS NULL AND analytical_correct IS NULL AND initial_difficulty IS NULL)",
            name="ck_assessment_attempt_v2_result",
        ),
    )


class AssessmentAnswer(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "assessment_answers"

    attempt_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    question_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_questions.id", ondelete="CASCADE"), nullable=True
    )
    response: Mapped[str] = mapped_column(Text, nullable=False, default="")
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    competency: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    record_format: Mapped[str] = mapped_column(String(20), server_default="legacy", nullable=False)
    snapshot_question_id: Mapped[Optional[str]] = mapped_column(String(120))
    selected_option_id: Mapped[Optional[str]] = mapped_column(String(80))
    saved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    attempt = relationship("AssessmentAttempt", back_populates="answers")

    __table_args__ = (
        ForeignKeyConstraint(
            ["attempt_id", "record_format"], ["assessment_attempts.id", "assessment_attempts.record_format"],
            ondelete="CASCADE", name="fk_assessment_answer_attempt_format",
        ),
        Index("ix_assessment_answers_attempt_id", "attempt_id"),
        Index(
            "uq_baseline_v2_answer_question", "attempt_id", "snapshot_question_id", unique=True,
            postgresql_where=text("record_format = 'baseline_v2'"),
        ),
        CheckConstraint(
            "(record_format = 'legacy' AND question_id IS NOT NULL AND competency IS NOT NULL AND "
            "snapshot_question_id IS NULL AND selected_option_id IS NULL AND saved_at IS NULL AND finalized_at IS NULL) OR "
            "(record_format = 'baseline_v2' AND question_id IS NULL AND snapshot_question_id IS NOT NULL AND "
            "length(snapshot_question_id) > 0 AND saved_at IS NOT NULL AND "
            "(selected_option_id IS NULL OR length(selected_option_id) > 0) AND "
            "(finalized_at IS NULL OR finalized_at >= saved_at))",
            name="ck_assessment_answer_format",
        ),
    )
