"""Persist authoritative lifecycle, clock exclusions and administrative provenance."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDPKMixin


class InternshipClockEvent(Base, UUIDPKMixin):
    __tablename__ = "internship_clock_events"

    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("internship_workspaces.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    details: Mapped[dict] = mapped_column(JSONB)


class StudentSuspension(Base):
    __tablename__ = "student_suspensions"

    student_id: Mapped[str] = mapped_column(String(100), ForeignKey("users.student_id"), primary_key=True)
    suspended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    restored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InternshipAdminAction(Base, UUIDPKMixin):
    __tablename__ = "internship_admin_actions"

    actor: Mapped[str] = mapped_column(String(100))
    target: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(String(1000))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(String(80))


class InternshipAIRequest(Base, UUIDPKMixin):
    __tablename__ = "internship_ai_requests"

    workspace_id: Mapped[UUID | None] = mapped_column(ForeignKey("internship_workspaces.id"), index=True)
    reference_id: Mapped[UUID | None] = mapped_column(index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    operation_id: Mapped[UUID] = mapped_column(index=True)
    operation: Mapped[str] = mapped_column(String(48))
    model: Mapped[str] = mapped_column(String(120))
    attempt: Mapped[int]
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    latency_ms: Mapped[int]
    http_status: Mapped[int | None]
    usage: Mapped[dict] = mapped_column(JSONB)
    outcome: Mapped[str] = mapped_column(String(80))
