"""Workspace-scoped workplace records and leased AI operations."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class WorkplaceAgent(Base):
    __tablename__ = "workplace_agents"

    id: Mapped[str] = mapped_column(String(30), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    responsibility: Mapped[str] = mapped_column(Text)


class WorkplaceOperation:
    status: Mapped[str] = mapped_column(String(16))
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(64))
    operations: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))


class WorkplaceMessage(Base, UUIDPKMixin, TimestampMixin, WorkplaceOperation):
    __tablename__ = "workplace_messages"

    workspace_id: Mapped[UUID]
    slot_id: Mapped[UUID]
    student_id: Mapped[str] = mapped_column(String(100))
    agent_id: Mapped[str] = mapped_column(ForeignKey("workplace_agents.id"))
    request_id: Mapped[UUID]
    digest: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    reply: Mapped[str | None] = mapped_column(Text)
    refused: Mapped[bool | None]
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (ForeignKeyConstraint(["slot_id", "workspace_id"], ["internship_slots.id", "internship_slots.workspace_id"]),)


class WorkplaceEvent(Base, UUIDPKMixin, TimestampMixin, WorkplaceOperation):
    __tablename__ = "workplace_events"

    workspace_id: Mapped[UUID]
    sprint_number: Mapped[int]
    schedule_key: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(16))
    mode: Mapped[str | None] = mapped_column(String(24))
    specification: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    verification: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active_seconds: Mapped[int | None]
    acknowledgement_late: Mapped[bool | None]
    resolution_late: Mapped[bool | None]

    __table_args__ = (ForeignKeyConstraint(["workspace_id", "sprint_number"], ["internship_sprints.workspace_id", "internship_sprints.number"]),)


class WorkplaceResponse(Base, UUIDPKMixin, TimestampMixin, WorkplaceOperation):
    __tablename__ = "workplace_responses"

    event_id: Mapped[UUID] = mapped_column(ForeignKey("workplace_events.id"))
    version: Mapped[int]
    request_id: Mapped[UUID]
    digest: Mapped[str] = mapped_column(String(64))
    format: Mapped[str] = mapped_column(String(12))
    evidence: Mapped[dict] = mapped_column(JSONB)
    manifest: Mapped[list] = mapped_column(JSONB)
    evaluation: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkplaceEvidence(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "workplace_evidence"

    workspace_id: Mapped[UUID]
    sprint_number: Mapped[int]
    source_id: Mapped[UUID]
    source_type: Mapped[str] = mapped_column(String(24))
    dimension: Mapped[str] = mapped_column(String(30))
    observation: Mapped[str] = mapped_column(Text)
    exclusion_reason: Mapped[str | None] = mapped_column(String(64))
    behaviour: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))

    __table_args__ = (ForeignKeyConstraint(["workspace_id", "sprint_number"], ["internship_sprints.workspace_id", "internship_sprints.number"]),)
