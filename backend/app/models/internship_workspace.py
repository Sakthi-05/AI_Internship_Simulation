"""Versioned Phase 2 workspace, sprint and abstract slot persistence."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


IN_PROGRESS_WORKSPACE_STATES = ("active", "paused", "sprint_review")


class InternshipWorkspace(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_workspaces"

    student_id: Mapped[str] = mapped_column(String(100))
    blueprint_id: Mapped[UUID] = mapped_column(unique=True)
    baseline_attempt_id: Mapped[UUID]
    locked_stack: Mapped[list] = mapped_column(JSONB)
    initial_difficulty: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(
            ["blueprint_id", "student_id", "baseline_attempt_id"],
            ["internship_blueprints.id", "internship_blueprints.student_id", "internship_blueprints.baseline_attempt_id"],
            name="fk_workspace_blueprint_scope",
        ),
        Index("uq_workspace_student_in_progress", "student_id", unique=True,
              postgresql_where=text("status IN ('active', 'paused', 'sprint_review')")),
        CheckConstraint("initial_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')", name="ck_workspace_difficulty"),
        CheckConstraint("status IN ('active', 'paused', 'sprint_review', 'completed', 'discontinued')", name="ck_workspace_status"),
    )


class InternshipSprint(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_sprints"

    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("internship_workspaces.id"))
    number: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))

    __table_args__ = (
        UniqueConstraint("workspace_id", "number", name="uq_workspace_sprint"),
        Index("uq_workspace_sprint_in_progress", "workspace_id", unique=True,
              postgresql_where=text("status IN ('active', 'review')")),
        CheckConstraint("number BETWEEN 1 AND 4", name="ck_internship_sprint_number"),
        CheckConstraint("status IN ('locked', 'active', 'review', 'completed')", name="ck_internship_sprint_status"),
    )


class InternshipSlot(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_slots"

    workspace_id: Mapped[UUID]
    sprint_number: Mapped[int]
    number: Mapped[int]
    sequence: Mapped[int]
    framework_slot_id: Mapped[str] = mapped_column(String(80))
    coverage: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(30))
    assigned_difficulty: Mapped[str | None] = mapped_column(String(20))

    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "sprint_number"], ["internship_sprints.workspace_id", "internship_sprints.number"],
            name="fk_internship_slot_sprint",
        ),
        UniqueConstraint("workspace_id", "sprint_number", "number", name="uq_internship_slot_number"),
        UniqueConstraint("workspace_id", "sequence", name="uq_internship_slot_sequence"),
        UniqueConstraint("id", "workspace_id", name="uq_internship_slot_workspace"),
        UniqueConstraint("workspace_id", "framework_slot_id", name="uq_internship_framework_slot"),
        CheckConstraint(
            "number BETWEEN 1 AND 5 AND sequence = (sprint_number - 1) * 5 + number", name="ck_internship_slot_number",
        ),
        CheckConstraint("assigned_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED', 'EXPERT')",
                        name="ck_internship_slot_difficulty"),
        CheckConstraint(
            "status IN ('locked', 'eligible', 'generating', 'generation_failed', 'available', 'started', "
            "'awaiting_evaluation', 'revision_required', 'accepted', 'conditional_pass')", name="ck_internship_slot_status",
        ),
    )


class InternshipProgressionEvent(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_progression_events"

    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("internship_workspaces.id"))
    authority_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(30))
    details: Mapped[dict] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("authority_id", "kind", name="uq_internship_progression_authority"),
        CheckConstraint("kind IN ('task_evaluation', 'sprint_review', 'task_correction')", name="ck_internship_progression_kind"),
    )
