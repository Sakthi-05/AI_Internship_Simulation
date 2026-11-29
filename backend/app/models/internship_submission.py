"""Editable document drafts and immutable practical submission evidence."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class InternshipSubmissionDraft(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_submission_drafts"

    task_id: Mapped[UUID] = mapped_column(ForeignKey("internship_task_specs.id"), unique=True)
    revision: Mapped[int]
    document: Mapped[str] = mapped_column(Text)


class InternshipSubmission(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_submissions"

    task_id: Mapped[UUID] = mapped_column(ForeignKey("internship_task_specs.id"))
    version: Mapped[int]
    request_id: Mapped[UUID]
    format: Mapped[str] = mapped_column(String(10))
    digest: Mapped[str] = mapped_column(String(64))
    evidence: Mapped[dict] = mapped_column(JSONB)
    manifest: Mapped[list] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("task_id", "version"),
        UniqueConstraint("task_id", "request_id"),
        UniqueConstraint("task_id", "digest"),
    )


class InternshipEvaluation(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_evaluations"

    submission_id: Mapped[UUID] = mapped_column(ForeignKey("internship_submissions.id"), unique=True)
    status: Mapped[str] = mapped_column(String(20))
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(60))
    model: Mapped[str | None] = mapped_column(String(120))
    schema_version: Mapped[str] = mapped_column(String(40))
    rubric_version: Mapped[str] = mapped_column(String(40))
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    outcome: Mapped[str | None] = mapped_column(String(30))
    operations: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
