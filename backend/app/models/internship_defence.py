"""Canonical sprint evidence, written defence and assessment."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKeyConstraint, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class InternshipDefence(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_defences"

    workspace_id: Mapped[UUID]
    sprint_number: Mapped[int]
    evidence: Mapped[dict] = mapped_column(JSONB)
    questions: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    answers: Mapped[dict] = mapped_column(JSONB)
    answer_revision: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(60))
    assessment: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    operations: Mapped[list] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("workspace_id", "sprint_number"),
        ForeignKeyConstraint(["workspace_id", "sprint_number"], ["internship_sprints.workspace_id", "internship_sprints.number"]),
    )
