"""Student-facing baseline contracts. Private keys have no field in active views."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AcknowledgeLegacy(StrictRequest):
    acknowledge: Literal[True]


class SaveAnswer(StrictRequest):
    option_id: str | None = Field(max_length=80)
    expected_saved_at: datetime | None


class PublicOption(BaseModel):
    id: str
    text: str


class PublicQuestion(BaseModel):
    id: str
    order: int
    prompt: str
    options: list[PublicOption]
    primary_skill_id: str
    complexity: str
    importance: str
    target_level: int | None = None


class SavedAnswer(BaseModel):
    question_id: str
    selected_option_id: str | None
    saved_at: datetime

    @field_serializer("saved_at")
    def serialize_timestamp(self, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)


class AttemptView(BaseModel):
    id: UUID
    status: str
    profile_revision_id: UUID
    assessment_version: str
    started_at: datetime | None
    deadline_at: datetime | None
    server_time: datetime
    duration_seconds: int = 1800
    question_count: int = 24
    instructions: str = "24 MCQs: 12 Foundational, 8 Application, 4 Analytical. Correct answers earn full weight; incorrect and unanswered earn zero."
    timer_policy: str = "After explicit start the timer cannot pause. Saved answers are finalized at expiry."
    failure_code: str | None = None
    questions: list[PublicQuestion] = Field(default_factory=list)
    saved_answers: list[SavedAnswer] = Field(default_factory=list)
    answered_count: int = 0
    unanswered_count: int = 24

    @field_serializer("started_at", "deadline_at", "server_time")
    def serialize_timestamp(self, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value else None


class BaselineStatus(BaseModel):
    attempt: AttemptView | None
    eligible_to_prepare: bool
    blockers: list[str]
    legacy_unfinished_ids: list[UUID]


class HistoryItem(BaseModel):
    id: UUID
    format: Literal["legacy", "baseline_v2"]
    status: str
    completed_at: datetime | None
    started_at: datetime | None
    profile_revision_id: UUID | None
    raw_correct_count: int | None
    weighted_percentage: float | None
    legacy_score: float | None
    initial_difficulty: str | None
