"""Versioned, offline scoring candidate; not used for canonical evaluations.

Only use with a rubric frozen before examining the submission. A numerical
result is intentionally unavailable when any criterion has insufficient evidence.
"""
import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from app.schemas.internship_task import GeneratedTask
from app.services.internship_evidence_compatibility import (
    compatible_criterion_evidence, criterion_evidence_requirement,
)


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RubricCriterion(FrozenModel):
    criterion_id: str = Field(min_length=1, max_length=120)
    weight_units: StrictInt = Field(gt=0, le=10000)


class FrozenRubric(FrozenModel):
    version: Literal["criterion-equal-v1"] = "criterion-equal-v1"
    task_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    criteria: tuple[RubricCriterion, ...] = Field(min_length=1, max_length=24)
    total_weight_units: StrictInt = Field(gt=0, le=240000)

    @model_validator(mode="after")
    def consistent_weights(self):
        ids = [item.criterion_id for item in self.criteria]
        if len(ids) != len(set(ids)) or sum(item.weight_units for item in self.criteria) != self.total_weight_units:
            raise ValueError("Rubric IDs and weight total must be consistent")
        if any(item.weight_units != 1 for item in self.criteria):
            raise ValueError("criterion-equal-v1 requires one equal unit per criterion")
        return self


class CreditEvidence(FrozenModel):
    path: str = Field(min_length=1, max_length=1200)
    excerpt: str = Field(min_length=1, max_length=1200)


class CriterionCredit(FrozenModel):
    criterion_id: str = Field(min_length=1, max_length=120)
    status: Literal["passed", "unmet", "insufficient"]
    credit_percent: Literal[0, 25, 50, 75, 100] | None
    explanation: str = Field(min_length=1, max_length=1200)
    missing: str | None = Field(default=None, max_length=1200)
    evidence: tuple[CreditEvidence, ...] = Field(default=(), max_length=8)

    @field_validator("credit_percent", mode="before")
    @classmethod
    def strict_credit(cls, value):
        if value is not None and type(value) is not int:
            raise ValueError("Credit must be an exact integer percentage or null")
        return value

    @model_validator(mode="after")
    def coherent_credit(self):
        if self.status == "insufficient":
            if self.credit_percent is not None or not self.missing or not self.missing.strip():
                raise ValueError("Insufficient evidence requires null credit and an explicit limitation")
        elif self.status == "passed":
            if self.credit_percent != 100 or not self.evidence or self.missing:
                raise ValueError("A passed criterion requires full credit, evidence and no missing requirement")
        elif self.credit_percent not in (0, 25, 50, 75) or not self.missing or not self.missing.strip():
            raise ValueError("An unmet criterion requires partial or zero credit and missing requirements")
        if self.credit_percent in (25, 50, 75) and not self.evidence:
            raise ValueError("Partial credit requires direct submitted evidence")
        if not self.explanation.strip():
            raise ValueError("A specific credit explanation is required")
        return self


def task_fingerprint(task: GeneratedTask) -> str:
    payload = task.model_dump(mode="json")
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def equal_rubric(task: GeneratedTask) -> FrozenRubric:
    ids = [item.id for item in task.criteria]
    if len(ids) != len(set(ids)):
        raise ValueError("Task criterion IDs must be unique")
    return FrozenRubric(task_fingerprint=task_fingerprint(task),
                        criteria=tuple(RubricCriterion(criterion_id=key, weight_units=1) for key in ids),
                        total_weight_units=len(ids))


def aggregate(rubric: FrozenRubric, task: GeneratedTask, credits: tuple[CriterionCredit, ...], evidence: dict[str, str]) -> int | None:
    if rubric.task_fingerprint != task_fingerprint(task):
        raise ValueError("Rubric does not match the frozen task specification")
    expected = {item.criterion_id for item in rubric.criteria}
    actual = {item.criterion_id for item in credits}
    if expected != actual or len(credits) != len(actual) or expected != {item.id for item in task.criteria}:
        raise ValueError("Credit records must cover the frozen criteria exactly once")
    criteria = {item.id: item for item in task.criteria}
    for item in credits:
        if any(ref.path not in evidence or ref.excerpt not in evidence[ref.path] for ref in item.evidence):
            raise ValueError("Credit cites unavailable or non-verbatim evidence")
        if item.credit_percent and not compatible_criterion_evidence(
                criterion_evidence_requirement(criteria[item.criterion_id]), item.evidence, task.submission_format):
            raise ValueError("Credit uses incompatible evidence")
    if any(item.status == "insufficient" for item in credits):
        return None
    by_id = {item.criterion_id: item for item in credits}
    weighted = sum(Decimal(item.weight_units) * Decimal(by_id[item.criterion_id].credit_percent)
                   for item in rubric.criteria)
    return int((weighted / Decimal(rubric.total_weight_units)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
