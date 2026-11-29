"""Authenticated student onboarding contracts."""

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_serializer

from app.schemas.technical_catalogue import CatalogueSkill
from app.schemas.technology_stacks import (
    CatalogueVersions, NormalizedTechnology, Rating, RoleID, ShortText, StrictInput,
    TechnologyChoice, TechnologyLabel, ValidationIssue, RatingNotice,
)


Fingerprint = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
SkillID = Annotated[str, StringConstraints(min_length=1, max_length=180)]


class DraftSelection(StrictInput):
    domain_id: RoleID
    role_id: RoleID
    expected_version: datetime | None = None


class VersionedMutation(StrictInput):
    expected_version: datetime


class TechnologyPreferencesUpdate(VersionedMutation):
    preferences: dict[TechnologyLabel, Rating | None] = Field(max_length=64)


class SkillRatingsUpdate(VersionedMutation):
    candidate_id: UUID | None = None
    ratings: dict[SkillID, Rating | None] = Field(max_length=100)


class CandidateCreate(VersionedMutation):
    template_id: RoleID | None = None
    technologies: list[TechnologyChoice] = Field(default_factory=list, max_length=38)
    explanation: ShortText | None = None


class AdditionalCreate(VersionedMutation):
    label: TechnologyLabel
    self_rating: Rating | None = None


class AdditionalSelection(VersionedMutation):
    excluded: bool
    self_rating: Rating | None = None


class Confirmation(StrictInput):
    candidate_id: UUID
    validation_id: UUID
    fingerprint: Fingerprint
    preview_version: Fingerprint


class RevisionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    revision_number: int
    domain_id: str
    role_id: str
    domain_label: str
    role_label: str
    catalogue_version: str
    skill_catalogue_version: str
    technology_catalogue_version: str
    rating_semantics_version: str
    status: str
    updated_at: datetime
    finalized_at: datetime | None

    @field_serializer("updated_at", "finalized_at")
    def serialize_utc(self, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value else None


class PreferenceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    technology_id: str | None
    original_label: str | None
    self_rating: int | None
    resolution_status: str


class AdditionalView(BaseModel):
    id: UUID
    original_label: str
    technology_id: str | None
    skill_id: str | None
    self_rating: int | None
    classification: str | None
    importance: str | None
    status: str
    excluded: bool
    validated_at: datetime | None
    explanation: str | None = None


class CandidateView(BaseModel):
    id: UUID
    source: str
    template_id: str | None
    submitted_choices: list[TechnologyChoice]
    normalized_choices: list[NormalizedTechnology]
    supporting_dependencies: list[str]
    fingerprint: str
    status: str


class ValidationView(BaseModel):
    id: UUID
    candidate_id: UUID
    fingerprint: str
    outcome: str | None
    contextual_state: str
    stale: bool
    issues: list[ValidationIssue]
    missing_preferences: list[str]
    suggested_correction: list[NormalizedTechnology]
    explanation: str | None = None


class DraftView(BaseModel):
    revision: RevisionView
    preferences: list[PreferenceView]
    ratings: dict[str, int]
    candidates: list[CandidateView]
    validations: list[ValidationView]
    additional_inputs: list[AdditionalView]


class ApplicableSkillView(CatalogueSkill):
    technology_id: str | None = None
    technology_label: str | None = None
    self_rating: int | None
    missing_rating: bool


class ApplicablePreview(BaseModel):
    candidate_id: UUID
    validation_id: UUID | None
    fingerprint: str
    preview_version: str
    versions: CatalogueVersions
    skills: list[ApplicableSkillView]
    missing_preferences: list[str]
    missing_ratings: list[str]
    unresolved_inputs: list[UUID]
    issues: list[ValidationIssue]
    notices: list[RatingNotice]
    capacity_valid: bool | None
    ready: bool


class FinalizedView(BaseModel):
    revision: RevisionView
    confirmed_stack_id: UUID
    candidate_id: UUID
    validation_id: UUID
    fingerprint: str
    snapshot_id: UUID
    skills: list[ApplicableSkillView]
    baseline_assessment_required: bool = True


class TechnicalProfileView(BaseModel):
    finalized: FinalizedView | None
    draft: RevisionView | None


class OnboardingStatus(BaseModel):
    state: str
    requirements: list[str]
    draft_id: UUID | None = None
    finalized_revision_id: UUID | None = None
    baseline_assessment_required: bool
    internship_eligible: Literal[False] = False
