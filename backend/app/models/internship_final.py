"""One leased and versioned final report per internship."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class InternshipFinal(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_finals"

    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("internship_workspaces.id"), unique=True)
    version: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))
    blockers: Mapped[list] = mapped_column(JSONB)
    snapshot: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    synthesis: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    report_data: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    pdf: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(80))
    operations: Mapped[list] = mapped_column(JSONB)
