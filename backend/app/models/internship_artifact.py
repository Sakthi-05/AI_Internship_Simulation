"""Accepted artifact identities and immutable evidence version rows."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class InternshipArtifact(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_artifacts"

    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("internship_workspaces.id"))
    category: Mapped[str] = mapped_column(String(40))
    logical_path: Mapped[str] = mapped_column(String(240))
    latest_accepted_version: Mapped[int]

    __table_args__ = (
        UniqueConstraint("workspace_id", "category", "logical_path", name="uq_internship_artifact_identity"),
        UniqueConstraint("id", "workspace_id", name="uq_internship_artifact_workspace"),
        CheckConstraint("latest_accepted_version > 0", name="ck_internship_artifact_current_version"),
        ForeignKeyConstraint(
            ["id", "latest_accepted_version"], ["internship_artifact_versions.artifact_id", "internship_artifact_versions.version"],
            name="fk_artifact_latest_accepted_version", deferrable=True, initially="DEFERRED", use_alter=True,
        ),
    )


class InternshipArtifactVersion(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "internship_artifact_versions"

    artifact_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    slot_id: Mapped[UUID]
    specification_id: Mapped[UUID]
    submission_id: Mapped[UUID]
    evaluation_id: Mapped[UUID]
    version: Mapped[int]
    content_hash: Mapped[str | None] = mapped_column(String(64))
    capabilities: Mapped[list] = mapped_column(JSONB)
    requirement_refs: Mapped[list] = mapped_column(JSONB)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    workplace_event_id: Mapped[UUID | None] = mapped_column(ForeignKey("workplace_events.id"))
    workplace_response_id: Mapped[UUID | None] = mapped_column(ForeignKey("workplace_responses.id"))

    __table_args__ = (
        ForeignKeyConstraint(
            ["artifact_id", "workspace_id"], ["internship_artifacts.id", "internship_artifacts.workspace_id"],
            name="fk_artifact_version_workspace",
        ),
        ForeignKeyConstraint(
            ["slot_id", "workspace_id"], ["internship_slots.id", "internship_slots.workspace_id"],
            name="fk_artifact_origin_workspace",
        ),
        ForeignKeyConstraint(
            ["specification_id", "slot_id"], ["internship_task_specs.id", "internship_task_specs.slot_id"],
            name="fk_artifact_task_specification",
        ),
        UniqueConstraint("artifact_id", "version", name="uq_internship_artifact_version"),
        UniqueConstraint("artifact_id", "evaluation_id", name="uq_internship_artifact_evaluation"),
        CheckConstraint("version > 0", name="ck_internship_artifact_version"),
    )
