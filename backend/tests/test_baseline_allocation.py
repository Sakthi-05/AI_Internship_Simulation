"""Allocation and independent language coverage across the curated catalogue."""

from collections import Counter
from uuid import UUID

import pytest

from app.schemas.technology_stacks import StackValidationRequest
from app.services.baseline_allocation import AllocationSkill, allocate_questions, WITH_OPTIONAL, WITHOUT_OPTIONAL
from app.services.technical_skill_catalogue import SkillCatalogueValidationError, SkillImportance, SkillSource
from app.services.technology_catalogue import Category, TEMPLATES, TECHNOLOGIES_BY_ID
from app.services.technology_stack_service import assess_stack, catalogue_versions, template_choices


def template_skills(template):
    assessment = assess_stack(StackValidationRequest(role_id=template.role_id, technologies=template_choices(template)))
    assert assessment.result.capacity_valid and not assessment.result.issues
    links = {link.skill_id: link.technology_id for link in assessment.links}
    result = []
    for item in assessment.skills:
        tech = TECHNOLOGIES_BY_ID.get(links.get(item.id))
        result.append(AllocationSkill(
            skill_id=item.id, role_id=item.role_id, name=item.name, description=item.description,
            display_order=item.display_order, importance=item.importance, assessment_weight=item.assessment_weight,
            skill_source=item.source, technology_id=tech.id if tech else None, technology_label=tech.name if tech else None,
        ))
    return tuple(result)


def allocate(template, skills):
    return allocate_questions(UUID(int=123), template.role_id, catalogue_versions(), skills)


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda item: item.id)
@pytest.mark.parametrize("optional", [0, 1, 2])
def test_matrix_and_complete_skill_coverage(template, optional):
    base = template_skills(template)
    languages = {key for key in template.required_technology_ids if TECHNOLOGIES_BY_ID[key].category == Category.PROGRAMMING_LANGUAGE}
    mapped = [item for item in base if item.technology_id in languages]
    assert {item.technology_id for item in mapped} == languages
    assert len(mapped) == len(languages)
    assert all(item.importance == SkillImportance.CRITICAL for item in mapped)
    skills = base + tuple(AllocationSkill(
        skill_id=f"extra-{index}", role_id=template.role_id, name=f"Optional {index}", description="Fixture additional skill",
        skill_source=SkillSource.ADDITIONAL, importance=SkillImportance.OPTIONAL,
        assessment_weight=1, display_order=len(base) + index + 1,
    ) for index in range(optional))
    plan = allocate(template, skills)
    assert plan == allocate(template, tuple(reversed(skills)))
    assert plan.total_questions == 24 and plan.weighted_maximum == (62 if optional else 65)
    assert set(plan.coverage) == {item.skill_id for item in skills}
    pairs = Counter((slot.complexity, slot.skill.importance) for slot in plan.slots)
    matrix = tuple(tuple(pairs[c, tier] for tier in SkillImportance) for c in plan.complexity_distribution)
    assert matrix == (WITH_OPTIONAL if optional else WITHOUT_OPTIONAL)
    if optional == 1:
        assert plan.coverage["extra-0"] == 2
    if optional == 2:
        assert plan.coverage["extra-0"] == plan.coverage["extra-1"] == 1


@pytest.mark.parametrize("case", ["duplicate", "missing", "weight", "critical", "intermediate", "optional"])
def test_invalid_snapshot(case):
    template = TEMPLATES[0]
    skills = template_skills(template)
    if case == "duplicate":
        skills += (skills[0],)
    elif case == "missing":
        skills = skills[1:]
    elif case == "weight":
        skills = (skills[0].model_copy(update={"assessment_weight": 1}), *skills[1:])
    else:
        tier = SkillImportance(case.upper())
        skills += tuple(skills[0].model_copy(update={
            "skill_id": f"extra-{i}", "importance": tier, "assessment_weight": 1,
            "display_order": 100 + i, "skill_source": SkillSource.ADDITIONAL,
        }) for i in range(18))
    with pytest.raises(SkillCatalogueValidationError):
        allocate(template, skills)
