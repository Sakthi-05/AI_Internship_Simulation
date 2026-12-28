"""Structured project planning and independent review contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Detail = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
Details = Annotated[list[Detail], Field(min_length=1, max_length=12)]
Identifiers = Annotated[list[ShortText], Field(max_length=40)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Milestone(StrictModel):
    sprint_number: Annotated[int, Field(ge=1, le=4)]
    description: Detail
    deliverables: list[Detail] = Field(default_factory=list, max_length=12)


class SlotPlan(StrictModel):
    slot_id: ShortText
    context: Detail
    skill_ids: Identifiers
    competency_ids: Identifiers
    artifact_categories: Identifiers
    depends_on_slot_ids: Identifiers


class Resources(StrictModel):
    development_environment: Literal["local", "local_emulator"]
    dataset_strategy: Literal["none", "synthetic", "bundled"]
    assumptions: Details


class Blueprint(StrictModel):
    title: ShortText
    workplace_context: Detail
    scenario: Detail
    problem_statement: Detail
    stakeholders: Details
    objectives: Details
    functional_requirements: Details
    nonfunctional_requirements: Details
    scope_boundaries: Details
    out_of_scope: Details
    technology_ids: Identifiers
    modules: Details
    milestones: Annotated[list[Milestone], Field(min_length=4, max_length=4)]
    slots: Annotated[list[SlotPlan], Field(min_length=20, max_length=20)]
    resources: Resources
    feasibility_notes: Details
    business_domain: Detail | None = None
    entities: list[Detail] = Field(default_factory=list, max_length=12)
    workflows: list[Detail] = Field(default_factory=list, max_length=12)
    business_rules: list[Detail] = Field(default_factory=list, max_length=12)


class GeneratedMilestone(Milestone):
    deliverables: Details


class GeneratedBlueprint(Blueprint):
    business_domain: Detail
    entities: Annotated[list[Detail], Field(min_length=2, max_length=12)]
    workflows: Annotated[list[Detail], Field(min_length=2, max_length=12)]
    business_rules: Details
    milestones: Annotated[list[GeneratedMilestone], Field(min_length=4, max_length=4)]


class Finding(StrictModel):
    criterion: ShortText
    verdict: Literal["APPROVED", "REJECTED", "INCONCLUSIVE"]
    severity: Literal["none", "minor", "major", "blocking"]
    reference: ShortText
    issue: Detail
    correction: Detail


class BlueprintReview(StrictModel):
    verdict: Literal["APPROVED", "REJECTED", "INCONCLUSIVE"]
    findings: Annotated[list[Finding], Field(min_length=1, max_length=32)]
    feasibility: Literal["FEASIBLE", "INFEASIBLE", "INCONCLUSIVE"]
