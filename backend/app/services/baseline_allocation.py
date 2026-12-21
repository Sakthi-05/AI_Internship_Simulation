"""Deterministic primary skill coverage under the Phase 1 matrices."""

from collections import Counter
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.baseline_snapshot import Complexity, DIFFICULTY_MARKS
from app.schemas.technology_stacks import CatalogueVersions
from app.services.technical_skill_catalogue import (
    SkillCatalogueValidationError, SkillDefinition, SkillImportance, SkillSource,
    list_skills_for_role, resolve_assessment_weight, validate_applicable_catalogue_capacity,
)
from app.services.simulation_capabilities import PERSONALIZED_ASSESSMENT, WEIGHTED_ASSESSMENT
from app.schemas.stack_first_onboarding import MAX_APPROVED_SKILLS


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
    target_level: int | None = Field(default=None, ge=1, le=5)
    self_rating: int | None = Field(default=None, ge=1, le=5)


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

    serialized = plan.model_dump(mode="json", exclude={"fingerprint"})
    for slot in serialized["slots"]:
        if plan.assessment_version != WEIGHTED_ASSESSMENT:
            slot.pop("self_rating", None)
        if plan.assessment_version == ASSESSMENT_VERSION:
            slot.pop("target_level", None)
    return sha256(dumps(serialized, sort_keys=True).encode()).hexdigest()


CALIBRATION_LEVELS = (1, 1, 2, 2, 2, 2, 3, 3, 4, 4, 5, 5)
QUESTION_COMPLEXITIES = (
    Complexity.FOUNDATIONAL, Complexity.FOUNDATIONAL, Complexity.APPLICATION, Complexity.APPLICATION, Complexity.ANALYTICAL,
)


def allocate_calibrated(snapshot_id, role_id, versions, entries) -> AllocationPlan:
    """Cover every rated skill and reserve 12 items at fixed calibration levels."""
    ordered = sorted(entries, key=lambda item: (item.display_order, item.skill_id))
    if not 1 <= len(ordered) <= MAX_APPROVED_SKILLS or len({item.skill_id for item in ordered}) != len(ordered):
        raise SkillCatalogueValidationError("The assessment supports one to twelve distinct approved skills.")
    if any(item.self_rating not in range(1, 6) or item.role_id != role_id or not item.technology_id
           or item.assessment_weight != resolve_assessment_weight(item.importance) for item in ordered):
        raise SkillCatalogueValidationError("Every approved skill must have one valid rating and a stack binding.")
    primary = [(entry, entry.self_rating) for entry in ordered]
    repeats = sorted(ordered, key=lambda item: (-item.assessment_weight, item.display_order))
    primary.extend((repeats[i % len(repeats)], repeats[i % len(repeats)].self_rating)
                   for i in range(MAX_APPROVED_SKILLS - len(primary)))
    # Spread the hardest calibration questions across different skills when possible.
    calibration = [(ordered[index % len(ordered)], level) for index, level in enumerate(CALIBRATION_LEVELS)]
    slots = tuple(AllocationSlot(
        slot_id=uuid5(snapshot_id, f"{PERSONALIZED_ASSESSMENT}:{order}"), order=order,
        complexity=QUESTION_COMPLEXITIES[level - 1], target_level=level,
        skill=AllocationSkill.model_validate(entry),
    ) for order, (entry, level) in enumerate(calibration + primary, 1))
    plan = AllocationPlan(
        snapshot_id=snapshot_id, role_id=role_id, catalogue_versions=versions,
        assessment_version=PERSONALIZED_ASSESSMENT, allocation_version="2.0.0", slots=slots,
        total_questions=len(slots), weighted_maximum=sum(slot.skill.assessment_weight for slot in slots),
        importance_distribution=dict(Counter(slot.skill.importance for slot in slots)),
        complexity_distribution=dict(Counter(slot.complexity for slot in slots)),
        coverage=dict(Counter(slot.skill.skill_id for slot in slots)), fingerprint="",
    )
    return plan.model_copy(update={"fingerprint": plan_fingerprint(plan)})


RATING_TARGETS = ((80, 20, 0), (60, 30, 10), (30, 50, 20), (20, 40, 40), (10, 30, 60))
ALLOCATION_WEIGHTS = {SkillImportance.CRITICAL: 3, SkillImportance.INTERMEDIATE: 2, SkillImportance.OPTIONAL: 1}


def _apportion(total, weights):
    """Largest remainder with stable input order as the tie-breaker."""
    denominator = sum(weights)
    shares = [divmod(total * weight, denominator) for weight in weights]
    allocation = [whole for whole, _ in shares]
    for index in sorted(range(len(weights)), key=lambda i: (-shares[i][1], i))[:total - sum(allocation)]:
        allocation[index] += 1
    return allocation


def allocate_personalized(snapshot_id, role_id, versions, entries) -> AllocationPlan:
    ordered = sorted(entries, key=lambda item: (item.display_order, item.skill_id))
    if not 1 <= len(ordered) <= MAX_APPROVED_SKILLS or len({item.skill_id for item in ordered}) != len(ordered):
        raise SkillCatalogueValidationError("The assessment supports one to twelve distinct approved skills.")
    if any(item.self_rating not in range(1, 6) or item.role_id != role_id or not item.technology_id
           or not item.technology_label or item.assessment_weight != resolve_assessment_weight(item.importance)
           for item in ordered):
        raise SkillCatalogueValidationError("Every approved skill must have one valid rating and a stack binding.")
    counts = [extra + 1 for extra in _apportion(24 - len(ordered), [ALLOCATION_WEIGHTS[item.importance] for item in ordered])]
    targets = [RATING_TARGETS[item.self_rating - 1] for item in ordered]
    matrix = [_apportion(count, target) for count, target in zip(counts, targets, strict=True)]
    totals = [sum(row[level] for row in matrix) for level in range(3)]
    for recipient in range(3):
        while totals[recipient] < 3:
            def deviation(i, donor):
                row, count, target = matrix[i], counts[i], targets[i]
                return (row[recipient] - row[donor]) * 100 + count * (target[donor] - target[recipient])

            index, donor = min(
                ((i, level) for i, row in enumerate(matrix) for level in range(3) if row[level] and totals[level] > 3),
                key=lambda cell: (deviation(*cell), *cell),
            )
            matrix[index][donor] -= 1
            matrix[index][recipient] += 1
            totals[donor] -= 1
            totals[recipient] += 1
    assignments = [(entry, difficulty, level) for difficulty, level in zip(Complexity, (1, 3, 5), strict=True)
                   for entry, row in zip(ordered, matrix, strict=True) for _ in range(row[DIFFICULTY_MARKS[difficulty] - 1])]
    slots = tuple(AllocationSlot(
        slot_id=uuid5(snapshot_id, f"{WEIGHTED_ASSESSMENT}:{order}"), order=order,
        complexity=difficulty, target_level=level, self_rating=entry.self_rating, skill=AllocationSkill.model_validate(entry),
    ) for order, (entry, difficulty, level) in enumerate(assignments, 1))
    plan = AllocationPlan(
        snapshot_id=snapshot_id, role_id=role_id, catalogue_versions=versions, assessment_version=WEIGHTED_ASSESSMENT,
        allocation_version="3.0.0", slots=slots, total_questions=24,
        weighted_maximum=sum(DIFFICULTY_MARKS[slot.complexity] for slot in slots),
        importance_distribution=dict(Counter(slot.skill.importance for slot in slots)),
        complexity_distribution=dict(Counter(slot.complexity for slot in slots)),
        coverage=dict(Counter(slot.skill.skill_id for slot in slots)), fingerprint="",
    )
    return plan.model_copy(update={"fingerprint": plan_fingerprint(plan)})
