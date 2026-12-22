"""Register artifacts from authorized evaluation results and resolve dependencies."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import and_, cast, func, or_, select, String
from sqlalchemy.orm import Session, aliased

from app.models import (
    InternshipArtifact, InternshipArtifactVersion, InternshipProgressionEvent, InternshipSlot, InternshipSubmission,
    InternshipTaskSpec, InternshipWorkspace, WorkplaceResponse,
)
from app.services.baseline_lifecycle import now
from app.services.internship_framework import Dependency


Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
CanonicalPath = Annotated[str, StringConstraints(min_length=1, max_length=240)]


class ArtifactEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Label
    logical_path: CanonicalPath
    content_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None
    capabilities: Annotated[list[Label], Field(max_length=24)]
    requirement_refs: Annotated[list[Label], Field(max_length=24)]
    reuse_version_id: UUID | None = None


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


def dependency_evidence(db: Session, workspace_id: UUID, dependencies: dict[str, list[ArtifactReference]]) -> dict:
    """Resolve frozen accepted versions, keeping their source distinct from the new submission."""
    resolved = {}
    remaining = 100_000
    for slot_id, references in dependencies.items():
        entries = []
        for reference in references:
            version = db.get(InternshipArtifactVersion, reference.version_id)
            artifact = db.get(InternshipArtifact, reference.artifact_id)
            if (not version or not artifact or version.workspace_id != workspace_id
                    or artifact.workspace_id != workspace_id or version.artifact_id != artifact.id
                    or _reference(artifact, version) != reference):
                raise MissingArtifactDependency(slot_id, reference.category)
            origin = (db.get(WorkplaceResponse, version.workplace_response_id) if version.workplace_response_id
                      else db.get(InternshipSubmission, version.submission_id))
            path = "document" if version.workplace_response_id and origin and origin.format == "document" else reference.logical_path
            content = None
            if origin and version.content_hash and any(
                entry["path"] == path and entry["sha256"] == version.content_hash for entry in origin.manifest
            ):
                content = origin.evidence.get(path)
            available = content is not None
            if available:
                excerpt = content[:remaining]
                remaining -= len(excerpt)
            else:
                excerpt = None
            entries.append(reference.model_dump(mode="json") | {
                "source": "accepted_dependency", "reference_id": f"accepted:{reference.version_id}",
                "content_hash": version.content_hash,
                "content": excerpt, "content_available": available,
                "content_truncated": available and len(excerpt) < len(content),
            })
        resolved[slot_id] = entries
    return resolved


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


def associated_version_ids(db: Session, workspace_id: UUID, task_ids: list[UUID]) -> set[UUID]:
    """Read explicit version associations from trusted completed progression events."""
    if not task_ids:
        return set()
    details = db.scalars(select(InternshipProgressionEvent.details).where(
        InternshipProgressionEvent.workspace_id == workspace_id,
        InternshipProgressionEvent.kind == "task_evaluation",
        InternshipProgressionEvent.details["task_id"].astext.in_([str(task_id) for task_id in task_ids]),
    ))
    return {UUID(value) for payload in details for value in payload.get("artifact_version_ids", [])}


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
            if artifact.reuse_version_id:
                reused = db.get(InternshipArtifactVersion, artifact.reuse_version_id)
                if (not reused or reused.artifact_id != row.id or reused.workspace_id != workspace_id
                        or not artifact.content_hash or reused.content_hash != artifact.content_hash):
                    raise ValueError("Invalid unchanged artifact version binding")
                stored.append(reused.id)
                continue
            latest = db.scalar(select(InternshipArtifactVersion).where(
                InternshipArtifactVersion.artifact_id == row.id,
                InternshipArtifactVersion.version == row.latest_accepted_version,
            ))
            if artifact.content_hash and latest and latest.content_hash == artifact.content_hash:
                stored.append(latest.id)
                continue
            row.latest_accepted_version += 1
        else:
            if artifact.reuse_version_id:
                raise ValueError("Invalid unchanged artifact version binding")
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
        original_evidence = select(origin.id).join(InternshipSlot, InternshipSlot.id == origin.slot_id).where(
            origin.artifact_id == InternshipArtifact.id, InternshipSlot.framework_slot_id == dependency.slot_id,
        ).exists()
        # Reusing an immutable version leaves its original slot intact. The
        # accepted progression event authorizes the additional slot association.
        reused_evidence = select(InternshipProgressionEvent.id).join(
            InternshipTaskSpec, cast(InternshipTaskSpec.id, String) == InternshipProgressionEvent.details["task_id"].astext,
        ).join(InternshipSlot, InternshipSlot.id == InternshipTaskSpec.slot_id).where(
            InternshipProgressionEvent.workspace_id == workspace_id,
            InternshipProgressionEvent.kind == "task_evaluation",
            InternshipSlot.workspace_id == workspace_id,
            InternshipSlot.framework_slot_id == dependency.slot_id,
            InternshipProgressionEvent.details["accepted_artifacts"].op("@>")(
                func.jsonb_build_array(func.jsonb_build_object(
                    "category", InternshipArtifact.category, "logical_path", InternshipArtifact.logical_path,
                ))
            ),
        ).exists()
        query = select(InternshipArtifact, InternshipArtifactVersion).join(
            InternshipArtifactVersion, and_(
                InternshipArtifactVersion.artifact_id == InternshipArtifact.id,
                InternshipArtifactVersion.version == InternshipArtifact.latest_accepted_version,
            ),
        ).where(
            InternshipArtifact.workspace_id == workspace_id, InternshipArtifact.category == dependency.artifact_category,
            or_(original_evidence, reused_evidence),
        ).order_by(InternshipArtifact.logical_path, InternshipArtifact.id)
        matches = [_reference(artifact, version) for artifact, version in db.execute(query)]
        if not matches:
            raise MissingArtifactDependency(dependency.slot_id, dependency.artifact_category)
        resolved.setdefault(dependency.slot_id, []).extend(matches)
    return resolved
