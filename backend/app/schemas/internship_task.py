"""Detailed practical task and verifier output contracts."""

from typing import Annotated, Literal

from pydantic import Field

from app.schemas.internship_blueprint import Detail, Details, Identifiers, ShortText, StrictModel


Difficulty = Literal["BEGINNER", "INTERMEDIATE", "ADVANCED", "EXPERT"]
DeliverableFormat = Literal["document", "zip"]
HOURS = {
    "document": {"BEGINNER": (1, 3), "INTERMEDIATE": (2, 5), "ADVANCED": (3, 7), "EXPERT": (4, 10)},
    "zip": {"BEGINNER": (2, 4), "INTERMEDIATE": (3, 8), "ADVANCED": (5, 12), "EXPERT": (6, 16)},
}


class Requirement(StrictModel):
    id: ShortText
    description: Detail


class Criterion(StrictModel):
    id: ShortText
    classification: Literal["mandatory", "improvement"]
    description: Detail
    expected_evidence: Detail
    requirement_id: ShortText
    skill_id: ShortText | None


class GeneratedTask(StrictModel):
    title: ShortText
    workplace_context: Detail
    objective: Detail
    requirements: Annotated[list[Requirement], Field(min_length=1, max_length=16)]
    deliverable: Detail
    implementation_outcomes: Details
    constraints: Details
    prerequisites: Identifiers
    dependency_version_ids: Identifiers
    skill_ids: Identifiers
    competency_ids: Identifiers
    technology_ids: Identifiers
    artifact_categories: Identifiers
    difficulty: Difficulty
    expected_hours: tuple[int, int]
    submission_format: DeliverableFormat
    criteria: Annotated[list[Criterion], Field(min_length=1, max_length=24)]
    evaluation_guidance: Detail
    clarification_boundaries: Detail
