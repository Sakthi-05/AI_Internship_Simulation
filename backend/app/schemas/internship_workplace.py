"""Structured workplace events, responses and qualitative evidence."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field
from pydantic.json_schema import SkipJsonSchema

from app.schemas.internship_blueprint import Detail, ShortText, StrictModel

Agent = Literal["manager", "technical_lead", "quality_reviewer", "peer"]
EventType = Literal[
    "requirement_clarification", "requirement_change", "bug_report", "priority_change",
    "technical_constraint_change", "manager_progress_enquiry", "technical_decision_request",
    "team_dependency_update", "review_feedback", "integration_issue",
]
EventMode = Literal["informational", "acknowledgement", "written", "decision", "technical_change"]
Dimension = Literal["adaptability", "communication", "collaboration", "professional_judgment", "time_management"]


class ChangeCriterion(StrictModel):
    id: ShortText
    description: Detail
    requirement_id: ShortText | None = None


class RequirementDelta(StrictModel):
    operation: Literal["add", "modify", "remove"]
    requirement_id: ShortText
    description: Detail | None


class ChangeSpecification(StrictModel):
    target_version_id: UUID
    format: Literal["document", "zip"]
    criteria: Annotated[list[ChangeCriterion], Field(min_length=1, max_length=6)]
    revised_description: Detail | None = None
    revised_deliverable: Detail | None = None
    requirements_delta: list[RequirementDelta] = Field(default_factory=list, max_length=6)
    canonical: SkipJsonSchema[dict | None] = None


class EventProposal(StrictModel):
    event_type: EventType
    agent_id: Agent
    mode: EventMode
    description: Detail
    justification: Detail
    references: Annotated[list[ShortText], Field(min_length=1, max_length=6)]
    action: Detail | None
    effort_hours: Annotated[float, Field(ge=0, le=4)]
    acknowledgement_hours: Literal[24] | None
    resolution_policy: Literal["none", "within_24_active_hours", "before_sprint_review"]
    change: ChangeSpecification | None


class OptionalEvent(StrictModel):
    event: EventProposal | None


class Observation(StrictModel):
    dimension: Dimension
    explanation: Detail
    path: ShortText
    excerpt: Detail
    evidence_id: ShortText | None = None
    basis: Literal["intent", "reported", "demonstrated"] | None = None
    quality: Literal["narrow", "substantive"] | None = None
    polarity: Literal["positive", "negative", "mixed"] | None = None
    impact: Literal["none", "minor", "material", "severe"] | None = None


class ResponseFinding(StrictModel):
    criterion_id: ShortText
    passed: bool
    path: ShortText
    excerpt: Detail
    explanation: Detail


class ResponseEvaluation(StrictModel):
    verdict: Literal["ACCEPTED", "REVISION_REQUIRED", "INCONCLUSIVE"]
    meaningful_revision: bool | None
    feedback: Detail
    findings: Annotated[list[ResponseFinding], Field(max_length=30)]
    observations: Annotated[list[Observation], Field(max_length=5)]
    artifact_path: ShortText | None
