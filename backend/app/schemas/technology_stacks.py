"""Read-only technology and stack negotiation API contracts."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.technical_catalogue import CatalogueSkill, SelfRatingLevel
from app.services.technical_skill_catalogue import SkillImportance, SkillRatingNotice
from app.services.technology_catalogue import Purpose, StackTemplate, Technology


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


TechnologyLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
RoleID = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Rating = Annotated[int, Field(strict=True, ge=0, le=5)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class TechnologyChoice(StrictInput):
    technology: TechnologyLabel
    purposes: tuple[Purpose, ...] = Field(default=(), max_length=4)


class StackPreferences(StrictInput):
    role_id: RoleID
    preferences: dict[TechnologyLabel, Rating] = Field(default_factory=dict, max_length=64)
    skill_ratings: dict[RoleID, Rating] = Field(default_factory=dict, max_length=64)


class StackValidationRequest(StackPreferences):
    domain_id: RoleID | None = None
    technologies: list[TechnologyChoice] = Field(min_length=1, max_length=38)
    explanation: ShortText | None = None
    additional_skill_inputs: list[TechnologyLabel] = Field(default_factory=list, max_length=12)


class Status(StrEnum):
    ACCEPTED = "ACCEPTED"
    MODIFICATION_REQUIRED = "MODIFICATION_REQUIRED"
    REJECTED = "REJECTED"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"


class CatalogueVersions(BaseModel):
    catalogue_version: str
    skill_catalogue_version: str
    technology_catalogue_version: str


class RoleTechnologies(BaseModel):
    technology_catalogue_version: str
    role_id: str
    technologies: list["TechnologyView"]
    self_rating_scale: list[SelfRatingLevel]


class TechnologyView(BaseModel):
    definition: Technology
    supported_roles: tuple[str, ...]
    exclusive_purposes: tuple[Purpose, ...]


class StackTemplateView(BaseModel):
    template: StackTemplate
    required_technologies: list[TechnologyView]
    optional_technologies: list[TechnologyView]
    supported_capabilities: tuple[str, ...]


class RoleTemplates(BaseModel):
    technology_catalogue_version: str
    role_id: str
    stacks: list[StackTemplateView]


class ValidationIssue(BaseModel):
    code: str
    detail: str
    technology_ids: tuple[str, ...] = ()
    skill_ids: tuple[str, ...] = ()


class RatingNotice(BaseModel):
    skill_id: str
    notice: SkillRatingNotice


class StackRecommendation(BaseModel):
    stack: StackTemplateView
    explanation: str
    missing_preferences: list[str]
    willing_to_learn: list[str]
    unavailable_optional_technologies: list[str]
    skill_rating_notices: list[RatingNotice]


class ExcludedStack(BaseModel):
    stack_id: str
    explanation: str
    technology_ids: tuple[str, ...] = ()


class StackRecommendations(BaseModel):
    versions: CatalogueVersions
    role_id: str
    recommendations: list[StackRecommendation]
    excluded_stacks: list[ExcludedStack]
    issues: list[ValidationIssue]
    skill_rating_notices: list[RatingNotice]
    explanation: str
    custom_stack_allowed: bool = True


class NormalizedTechnology(BaseModel):
    model_config = ConfigDict(frozen=True)

    technology_id: str
    purposes: tuple[Purpose, ...]


class NormalizedCandidate(BaseModel):
    model_config = ConfigDict(frozen=True)

    role_id: str
    domain_id: str | None
    technologies: tuple[NormalizedTechnology, ...]
    unverified_technologies: tuple[TechnologyChoice, ...] = ()
    template_id: str | None = None


class DeterministicResult(BaseModel):
    issues: list[ValidationIssue]
    missing_preferences: list[str]
    capacity_valid: bool | None = None
    supported_capabilities: tuple[str, ...] = ()
    supporting_prerequisites: tuple[str, ...] = ()


class TechnologyFinding(StrictInput):
    technology_id: TechnologyLabel
    explanation: ShortText


class SkillInputKind(StrEnum):
    TECHNOLOGY_ALIAS = "TECHNOLOGY_ALIAS"
    ROLE_SKILL = "ROLE_SKILL"
    STACK_SKILL = "STACK_SKILL"
    DISTINCT_ADDITIONAL_SKILL = "DISTINCT_ADDITIONAL_SKILL"
    SUPPORTING_TECHNOLOGY = "SUPPORTING_TECHNOLOGY"
    UNKNOWN_TECHNOLOGY = "UNKNOWN_TECHNOLOGY"
    IRRELEVANT_OR_CONFLICTING = "IRRELEVANT_OR_CONFLICTING"


class SkillSuggestion(StrictInput):
    name: TechnologyLabel
    kind: SkillInputKind
    explanation: ShortText
    reference_id: TechnologyLabel | None = None
    suggested_importance: SkillImportance | None = None


class ContextualReview(StrictInput):
    status: Status
    explanation: ShortText
    technology_findings: list[TechnologyFinding] = Field(max_length=38)
    compatibility_findings: list[ShortText] = Field(max_length=12)
    missing_requirements: list[ShortText] = Field(max_length=12)
    suggested_correction: list[TechnologyChoice] = Field(max_length=38)
    feasibility_concerns: list[ShortText] = Field(max_length=12)
    unresolved_technology_identities: list[TechnologyLabel] = Field(max_length=38)
    additional_skill_suggestions: list[SkillSuggestion] = Field(max_length=12)


class ContextualState(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    NOT_RUN = "NOT_RUN"
    COMPLETED = "COMPLETED"
    INCONCLUSIVE = "INCONCLUSIVE"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    INVALID_RESPONSE = "INVALID_RESPONSE"


class ContextualResult(BaseModel):
    state: ContextualState
    review: ContextualReview | None = None
    model_identifier: str | None = None


class AssessedTechnologySkill(BaseModel):
    skill_id: str
    technology_id: str


class StackValidationResponse(BaseModel):
    versions: CatalogueVersions
    candidate: NormalizedCandidate
    deterministic: DeterministicResult
    contextual: ContextualResult
    status: Status
    suggested_correction: tuple[NormalizedTechnology, ...] = ()
    applicable_skills: list[CatalogueSkill] = Field(default_factory=list)
    technology_skill_links: list[AssessedTechnologySkill] = Field(default_factory=list)
    skill_rating_notices: list[RatingNotice] = Field(default_factory=list)
    additional_skill_findings: list[SkillSuggestion] = Field(default_factory=list)
    validation_fingerprint: str | None = None
    confirmation_required: bool = True
