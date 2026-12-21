"""Requests and reviewed data for stack-first onboarding."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.services.technical_skill_catalogue import SkillImportance
from app.services.technology_catalogue import Purpose

MAX_APPROVED_SKILLS = 12
RATING_SCALE = (
    (1, "Beginner", "Little or no practical experience."),
    (2, "Basic", "Understands fundamental concepts."),
    (3, "Intermediate", "Can complete common tasks independently."),
    (4, "Proficient", "Comfortable with complex implementations."),
    (5, "Advanced", "Strong understanding and independent problem-solving ability."),
)
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Feedback = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GoalReview(Strict):
    status: Literal["approved", "requires_clarification", "rejected"]
    feedback: Feedback
    reason: Feedback | None = None

    @model_validator(mode="after")
    def require_reason(self):
        if self.status != "approved" and self.reason is None:
            raise ValueError("A nonapproval must include a reason")
        return self


class DomainSelection(Strict):
    domain_id: Label
    expected_version: str | None = None


class StackSelection(Strict):
    template_id: Label | None = None
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)] | None = None
    expected_version: str

    @model_validator(mode="after")
    def one_source(self):
        if bool(self.template_id) == bool(self.description):
            raise ValueError("Supply a popular stack ID or a custom stack description")
        return self


class ProposedTechnology(Strict):
    name: Label
    purposes: list[Purpose] = Field(min_length=1, max_length=4)
    responsibility: Feedback | None = None


class ProposedSkill(Strict):
    name: Label
    description: Feedback
    technology: Label
    importance: SkillImportance
    evidence: Literal["source", "schema", "query", "tests_as_source", "report", "design"]
    artifact_extension: Label | None = None


class StackReview(Strict):
    status: Literal["accepted", "requires_revision", "rejected"]
    feedback: Feedback
    revision_cause: Literal["prerequisite_or_shared_purpose", "other"] | None = None
    role_id: Label | None = None
    technologies: list[ProposedTechnology] = Field(default_factory=list, max_length=12)
    skills: list[ProposedSkill] = Field(default_factory=list, max_length=24)
    problematic_technologies: list[Label] = Field(default_factory=list, max_length=12)
    suggested_corrections: list[Feedback] = Field(default_factory=list, max_length=8)
    suggested_stack: list[Label] = Field(default_factory=list, max_length=12)


class StackToken(Strict):
    candidate_id: UUID
    validation_id: UUID
    expected_version: str


class RatingEntry(Strict):
    skill_id: Label
    rating: int = Field(strict=True, ge=1, le=5)


class RatingsSubmission(StackToken):
    ratings: list[RatingEntry] = Field(min_length=1, max_length=MAX_APPROVED_SKILLS)

    @model_validator(mode="after")
    def unique_ratings(self):
        if len({item.skill_id for item in self.ratings}) != len(self.ratings):
            raise ValueError("Provide exactly one rating per skill")
        return self


class ApprovedTechnology(Strict):
    technology_id: Label
    technology_label: Label
    purposes: list[Purpose]


class ApprovedSkill(Strict):
    id: Label
    name: Label
    description: Feedback
    technology_id: Label
    importance: SkillImportance
    evidence: Literal["source", "schema", "query", "tests_as_source", "report", "design"]
    artifact_extension: Label | None = None


class DraftConfiguration(Strict):
    revision_id: UUID
    domain_id: Label
    expected_version: str
    role_id: Label | None = None
    candidate_id: UUID | None = None
    validation_id: UUID | None = None
    status: Literal["accepted"] | None = None
    feedback: Feedback | None = None
    technologies: list[ApprovedTechnology] | None = None
    skills: list[ApprovedSkill] | None = None
    confirmed: bool | None = None
    ratings: dict[str, int] | None = None


class StackFeedback(Strict):
    domain_id: Label
    expected_version: str
    field: Literal["description"]
    status: Literal["requires_revision", "rejected"]
    feedback: Feedback
    problematic_technologies: list[Label]
    suggested_corrections: list[Feedback]
    suggested_stack: list[Label]


class PopularStack(Strict):
    id: Label
    name: Label
    domain_id: Label
    role_id: Label
    technologies: list[ApprovedTechnology]
    skills: list[ApprovedSkill]
    simulation_scope: str


class PopularStacks(Strict):
    domain_id: Label
    stacks: list[PopularStack]
