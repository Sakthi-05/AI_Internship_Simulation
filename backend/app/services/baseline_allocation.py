"""Deterministic primary skill coverage under the Phase 1 matrices."""

from collections import Counter
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.baseline_snapshot import Complexity
from app.schemas.technology_stacks import CatalogueVersions
from app.services.technical_skill_catalogue import (
    SkillCatalogueValidationError, SkillDefinition, SkillImportance, SkillSource,
    list_skills_for_role, resolve_assessment_weight, validate_applicable_catalogue_capacity,
)


ASSESSMENT_VERSION = "baseline-v2.1"
ALLOCATION_VERSION = "1.0.0"
SCORING_VERSION = "1.0.0"
WITH_OPTIONAL = ((8, 3, 1), (5, 2, 1), (3, 1, 0))
WITHOUT_OPTIONAL = ((9, 3, 0), (5, 3, 0), (3, 1, 0))


class AllocationSkill(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)

    skill_id: str = Field(min_length=1)
    role_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    skill_source: SkillSource
    importance: SkillImportance
    assessment_weight: int = Field(strict=True)
    display_order: int = Field(gt=0)
    technology_id: str | None = None
    technology_label: str | None = None


class AllocationSlot(BaseModel):
    model_config = ConfigDict(frozen=True)

    slot_id: UUID
    order: int
    complexity: Complexity
    skill: AllocationSkill


class AllocationPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    snapshot_id: UUID
    role_id: str
    catalogue_versions: CatalogueVersions
    assessment_version: str = ASSESSMENT_VERSION
    allocation_version: str = ALLOCATION_VERSION
    slots: tuple[AllocationSlot, ...]
    total_questions: int
    weighted_maximum: int
    importance_distribution: dict[SkillImportance, int]
    complexity_distribution: dict[Complexity, int]
    coverage: dict[str, int]
    fingerprint: str


def allocate_questions(
    snapshot_id: UUID, role_id: str, versions: CatalogueVersions, skills: tuple[AllocationSkill, ...],
) -> AllocationPlan:
    ordered = sorted(skills, key=lambda item: (item.display_order, item.skill_id))
    validate_applicable_catalogue_capacity(role_id, (
        SkillDefinition(
            id=item.skill_id, role_id=item.role_id, name=item.name, description=item.description,
            source=item.skill_source, importance=item.importance, display_order=item.display_order,
        ) for item in ordered
    ))
    if len({item.display_order for item in ordered}) != len(ordered):
        raise SkillCatalogueValidationError("Snapshot skill display order must be unique")
    by_id = {item.skill_id: item for item in ordered}
    for required in list_skills_for_role(role_id):
        actual = by_id.get(required.id)
        if not actual or actual.skill_source != required.source or actual.importance != required.importance:
            raise SkillCatalogueValidationError(f"Missing or inconsistent mandatory skill: {required.id}")
    for item in ordered:
        if item.assessment_weight != resolve_assessment_weight(item.importance):
            raise SkillCatalogueValidationError(f"Invalid assessment weight: {item.skill_id}")
        if item.skill_source == SkillSource.STACK_SPECIFIC and not (item.technology_id and item.technology_label):
            raise SkillCatalogueValidationError(f"Missing stack technology context: {item.skill_id}")

    by_tier = {tier: [item for item in ordered if item.importance == tier] for tier in SkillImportance}
    matrix = WITH_OPTIONAL if by_tier[SkillImportance.OPTIONAL] else WITHOUT_OPTIONAL
    coverage: Counter[str] = Counter()
    slots: list[AllocationSlot] = []
    # Round robin within each tier gives every skill primary coverage before repeats.
    for complexity, counts in zip(Complexity, matrix, strict=True):
        for tier, count in zip(SkillImportance, counts, strict=True):
            eligible = by_tier[tier]
            if count and not eligible:
                raise SkillCatalogueValidationError(f"No applicable {tier.value} skill for required slots")
            for _ in range(count):
                skill = min(eligible, key=lambda item: (coverage[item.skill_id], item.display_order, item.skill_id))
                order = len(slots) + 1
                slots.append(AllocationSlot(
                    slot_id=uuid5(snapshot_id, f"{ALLOCATION_VERSION}:{order}"),
                    order=order, complexity=complexity, skill=skill,
                ))
                coverage[skill.skill_id] += 1
    if set(coverage) != set(by_id):
        raise SkillCatalogueValidationError("Allocation lacks primary coverage")
    plan = AllocationPlan(
        snapshot_id=snapshot_id, role_id=role_id, catalogue_versions=versions, slots=tuple(slots),
        total_questions=len(slots), weighted_maximum=sum(slot.skill.assessment_weight for slot in slots),
        importance_distribution=dict(Counter(slot.skill.importance for slot in slots)),
        complexity_distribution=dict(Counter(slot.complexity for slot in slots)),
        coverage=dict(coverage), fingerprint="",
    )
    return plan.model_copy(update={"fingerprint": plan_fingerprint(plan)})


def plan_fingerprint(plan: AllocationPlan) -> str:
    from hashlib import sha256
    from json import dumps

    return sha256(dumps(plan.model_dump(mode="json", exclude={"fingerprint"}), sort_keys=True).encode()).hexdigest()
