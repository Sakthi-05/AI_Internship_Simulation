"""Phase 2 independently verified practical task persistence."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class InternshipTaskOperation(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_task_operations"

    slot_id: Mapped[UUID] = mapped_column(ForeignKey("internship_slots.id"))
    status: Mapped[str] = mapped_column(String(20))
    lease_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(60))
    attempts: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correction_event_id: Mapped[UUID | None] = mapped_column(ForeignKey("internship_progression_events.id"))

    __table_args__ = (
        Index("uq_internship_slot_generating_operation", "slot_id", unique=True, postgresql_where=text("status = 'generating'")),
        CheckConstraint("status IN ('generating', 'failed', 'published')", name="ck_internship_task_operation_status"),
    )


class InternshipTaskSpec(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_task_specs"

    slot_id: Mapped[UUID] = mapped_column(ForeignKey("internship_slots.id"))
    operation_id: Mapped[UUID] = mapped_column(ForeignKey("internship_task_operations.id"), unique=True)
    version: Mapped[int]
    specification_version: Mapped[str] = mapped_column(String(40))
    content: Mapped[dict] = mapped_column(JSONB)
    dependency_snapshot: Mapped[dict] = mapped_column(JSONB)
    verification: Mapped[dict] = mapped_column(JSONB)
    adaptation: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("slot_id", "version", name="uq_internship_task_slot_version"),
        UniqueConstraint("id", "slot_id", name="uq_internship_task_spec_slot"),
        CheckConstraint("version > 0", name="ck_internship_task_version"),
    )
