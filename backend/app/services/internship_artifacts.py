"""Register artifacts from authorized evaluation results and resolve dependencies."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import and_, select
from sqlalchemy.orm import Session, aliased

from app.models import InternshipArtifact, InternshipArtifactVersion, InternshipSlot, InternshipWorkspace
from app.services.baseline_lifecycle import now
from app.services.internship_framework import Dependency


Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]


class ArtifactEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Label
    logical_path: Label
    content_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None
    capabilities: Annotated[list[Label], Field(max_length=20)]
    requirement_refs: Annotated[list[Label], Field(max_length=20)]


@dataclass(frozen=True, slots=True)
class AcceptedEvaluation:
    """Internal Phase 3 contract after authoritative evaluation commits its decision."""

    evaluation_id: UUID
    submission_id: UUID
    specification_id: UUID
    slot_id: UUID
    artifacts: tuple[ArtifactEvidence, ...]


class ArtifactReference(BaseModel):
    artifact_id: UUID
    version_id: UUID
    version: int
    category: str
    logical_path: str
    capabilities: list[str]
    requirement_refs: list[str]
    accepted_at: datetime


class MissingArtifactDependency(Exception):
    def __init__(self, slot_id: str, category: str):
        super().__init__(f"Missing accepted {category} dependency for {slot_id}")
        self.slot_id = slot_id
        self.category = category


def _reference(artifact: InternshipArtifact, version: InternshipArtifactVersion) -> ArtifactReference:
    return ArtifactReference(
        artifact_id=artifact.id, version_id=version.id, version=version.version, category=artifact.category,
        logical_path=artifact.logical_path, capabilities=version.capabilities,
        requirement_refs=version.requirement_refs, accepted_at=version.accepted_at,
    )


def latest_artifacts(db: Session, workspace_id: UUID, *, limit: int, offset: int) -> list[ArtifactReference]:
    query = select(InternshipArtifact, InternshipArtifactVersion).join(
        InternshipArtifactVersion, and_(
            InternshipArtifactVersion.artifact_id == InternshipArtifact.id,
            InternshipArtifactVersion.version == InternshipArtifact.latest_accepted_version,
        ),
    ).where(InternshipArtifact.workspace_id == workspace_id).order_by(
        InternshipArtifact.logical_path, InternshipArtifact.id,
    ).limit(limit).offset(offset)
    return [_reference(artifact, version) for artifact, version in db.execute(query)]


def register_accepted(
    db: Session, workspace_id: UUID, evaluation: AcceptedEvaluation, allowed_categories: tuple[str, ...],
) -> tuple[UUID, ...]:
    """Internal only. Call in the same transaction as later trusted progression."""
    db.scalar(select(InternshipWorkspace.id).where(InternshipWorkspace.id == workspace_id).with_for_update())
    slot = db.scalar(select(InternshipSlot).where(
        InternshipSlot.id == evaluation.slot_id, InternshipSlot.workspace_id == workspace_id,
    ))
    if not slot or slot.status not in {"accepted", "conditional_pass"}:
        raise ValueError("An accepted slot in the internship is required")
    keys = {(artifact.category, artifact.logical_path) for artifact in evaluation.artifacts}
    if len(keys) != len(evaluation.artifacts) or any(category not in allowed_categories for category, _ in keys):
        raise ValueError("Invalid artifact categories or duplicate artifact identity")

    stored = []
    for artifact in evaluation.artifacts:
        row = db.scalar(select(InternshipArtifact).where(
            InternshipArtifact.workspace_id == workspace_id,
            InternshipArtifact.category == artifact.category, InternshipArtifact.logical_path == artifact.logical_path,
        ))
        if row:
            existing = db.scalar(select(InternshipArtifactVersion).where(
                InternshipArtifactVersion.artifact_id == row.id,
                InternshipArtifactVersion.evaluation_id == evaluation.evaluation_id,
            ))
            if existing:
                if (
                    existing.submission_id != evaluation.submission_id or existing.specification_id != evaluation.specification_id
                    or existing.slot_id != evaluation.slot_id or existing.content_hash != artifact.content_hash
                    or existing.capabilities != artifact.capabilities or existing.requirement_refs != artifact.requirement_refs
                ):
                    raise ValueError("Conflicting replay of accepted artifact evidence")
                stored.append(existing.id)
                continue
            row.latest_accepted_version += 1
        else:
            row = InternshipArtifact(
                workspace_id=workspace_id, category=artifact.category,
                logical_path=artifact.logical_path, latest_accepted_version=1,
            )
            db.add(row)
            db.flush()
        version = InternshipArtifactVersion(
            artifact_id=row.id, workspace_id=workspace_id, slot_id=slot.id,
            specification_id=evaluation.specification_id, submission_id=evaluation.submission_id,
            evaluation_id=evaluation.evaluation_id, version=row.latest_accepted_version,
            content_hash=artifact.content_hash, capabilities=artifact.capabilities,
            requirement_refs=artifact.requirement_refs, accepted_at=now(),
        )
        db.add(version)
        db.flush()
        stored.append(version.id)
    return tuple(stored)


def resolve_dependencies(
    db: Session, workspace_id: UUID, dependencies: tuple[Dependency, ...],
) -> dict[str, list[ArtifactReference]]:
    resolved: dict[str, list[ArtifactReference]] = {}
    origin = aliased(InternshipArtifactVersion)
    for dependency in dependencies:
        evidence = select(origin.id).join(InternshipSlot, InternshipSlot.id == origin.slot_id).where(
            origin.artifact_id == InternshipArtifact.id, InternshipSlot.framework_slot_id == dependency.slot_id,
        ).exists()
        query = select(InternshipArtifact, InternshipArtifactVersion).join(
            InternshipArtifactVersion, and_(
                InternshipArtifactVersion.artifact_id == InternshipArtifact.id,
                InternshipArtifactVersion.version == InternshipArtifact.latest_accepted_version,
            ),
        ).where(
            InternshipArtifact.workspace_id == workspace_id, InternshipArtifact.category == dependency.artifact_category,
            evidence,
        ).order_by(InternshipArtifact.logical_path, InternshipArtifact.id)
        matches = [_reference(artifact, version) for artifact, version in db.execute(query)]
        if not matches:
            raise MissingArtifactDependency(dependency.slot_id, dependency.artifact_category)
        resolved.setdefault(dependency.slot_id, []).extend(matches)
    return resolved
