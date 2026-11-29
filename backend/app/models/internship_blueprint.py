"""Persist generated internship candidates before explicit confirmation."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class InternshipBlueprint(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_blueprints"

    student_id: Mapped[str] = mapped_column(String(100))
    profile_revision_id: Mapped[UUID]
    confirmed_stack_id: Mapped[UUID]
    skill_snapshot_id: Mapped[UUID]
    baseline_attempt_id: Mapped[UUID] = mapped_column(ForeignKey("assessment_attempts.id"))
    specification_versions: Mapped[dict] = mapped_column(JSONB)
    framework_version: Mapped[str] = mapped_column(String(40))
    blueprint_version: Mapped[str] = mapped_column(String(40))
    ordinal: Mapped[int] = mapped_column(Integer)
    round_number: Mapped[int] = mapped_column(Integer, server_default="1")
    original_id: Mapped[UUID | None]
    status: Mapped[str] = mapped_column(String(20))
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    generation_metadata: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    verification_metadata: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(60))

    __table_args__ = (
        ForeignKeyConstraint(
            ["profile_revision_id", "student_id"], ["technical_profile_revisions.id", "technical_profile_revisions.student_id"],
            name="fk_blueprint_owned_profile",
        ),
        ForeignKeyConstraint(
            ["confirmed_stack_id", "profile_revision_id"],
            ["confirmed_technology_stacks.id", "confirmed_technology_stacks.profile_revision_id"],
            name="fk_blueprint_owned_stack",
        ),
        ForeignKeyConstraint(
            ["skill_snapshot_id", "profile_revision_id"], ["applicable_skill_snapshots.id", "applicable_skill_snapshots.profile_revision_id"],
            name="fk_blueprint_owned_snapshot",
        ),
        ForeignKeyConstraint(
            ["original_id", "student_id", "baseline_attempt_id", "round_number"],
            ["internship_blueprints.id", "internship_blueprints.student_id",
             "internship_blueprints.baseline_attempt_id", "internship_blueprints.round_number"],
            name="fk_blueprint_original_scope",
        ),
        UniqueConstraint("id", "student_id", "baseline_attempt_id", name="uq_blueprint_scope"),
        UniqueConstraint("id", "student_id", "baseline_attempt_id", "round_number", name="uq_blueprint_round_scope"),
        UniqueConstraint("student_id", "baseline_attempt_id", "round_number", "ordinal", name="uq_blueprint_ordinal"),
        CheckConstraint("round_number > 0", name="ck_blueprint_round"),
        CheckConstraint(
            "(ordinal = 1 AND original_id IS NULL) OR (ordinal = 2 AND original_id IS NOT NULL AND original_id <> id)",
            name="ck_blueprint_ordinal",
        ),
        CheckConstraint("status IN ('generating', 'verified', 'failed')", name="ck_blueprint_status"),
        CheckConstraint(
            "(status = 'generating' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR "
            "(status <> 'generating' AND lease_token IS NULL AND lease_until IS NULL)",
            name="ck_blueprint_lease",
        ),
        CheckConstraint(
            "(status = 'verified' AND content IS NOT NULL AND verification_metadata IS NOT NULL AND verified_at IS NOT NULL) OR "
            "(status <> 'verified' AND content IS NULL AND verification_metadata IS NULL AND verified_at IS NULL)",
            name="ck_blueprint_publication",
        ),
    )
