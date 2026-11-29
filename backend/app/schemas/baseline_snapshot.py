"""Private persistence contract for verified baseline v2 questions."""

from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.services.technical_skill_catalogue import SkillImportance, resolve_assessment_weight


SnapshotID = Annotated[str, StringConstraints(min_length=1, max_length=120)]
SkillID = Annotated[str, StringConstraints(min_length=1, max_length=180)]
OptionID = Annotated[str, StringConstraints(min_length=1, max_length=80)]
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Complexity(StrEnum):
    FOUNDATIONAL = "FOUNDATIONAL"
    APPLICATION = "APPLICATION"
    ANALYTICAL = "ANALYTICAL"


class PrivateSnapshotRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SnapshotOption(PrivateSnapshotRecord):
    id: OptionID
    text: NonEmptyText


class BaselineQuestionSnapshot(PrivateSnapshotRecord):
    question_id: SnapshotID
    allocation_slot_id: SnapshotID | None = None
    display_order: int = Field(gt=0)
    prompt: NonEmptyText
    options: tuple[SnapshotOption, SnapshotOption, SnapshotOption, SnapshotOption]
    correct_option_id: OptionID
    explanation: NonEmptyText
    primary_skill_id: SkillID
    secondary_skill_ids: tuple[SkillID, ...] = ()
    importance: SkillImportance
    weight: int = Field(strict=True)
    complexity: Complexity
    generation_metadata: dict[str, Any] = Field(default_factory=dict)
    verification_metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_question_structure(self):
        option_ids = {option.id for option in self.options}
        if len(option_ids) != 4 or self.correct_option_id not in option_ids:
            raise ValueError("Expected four distinct option IDs and one matching correct option ID")
        if self.weight != resolve_assessment_weight(self.importance):
            raise ValueError("Question weight must match skill importance")
        if self.primary_skill_id in self.secondary_skill_ids or len(set(self.secondary_skill_ids)) != len(self.secondary_skill_ids):
            raise ValueError("Secondary skill IDs must be distinct from each other and the primary skill")
        return self


class PrivateBaselineSnapshot(PrivateSnapshotRecord):
    snapshot_version: NonEmptyText
    questions: tuple[BaselineQuestionSnapshot, ...] = Field(min_length=24, max_length=24)

    @model_validator(mode="after")
    def validate_snapshot_identity(self):
        if len({question.question_id for question in self.questions}) != len(self.questions):
            raise ValueError("Duplicate question IDs")
        if [question.display_order for question in self.questions] != list(range(1, len(self.questions) + 1)):
            raise ValueError("Questions must be stored in contiguous display order")
        return self
