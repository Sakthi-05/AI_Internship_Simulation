"""Fixed framework integrity and real Phase 1 stack compatibility."""

import pytest

from app.schemas.technical_onboarding import ApplicableSkillView
from app.schemas.technology_stacks import StackValidationRequest
from app.services.internship_framework import COMMON_COMPETENCIES, FRAMEWORKS, skill_opportunities
from app.services.technical_domain_catalog import list_active_roles
from app.services.technical_skill_catalogue import list_skills_for_role
from app.services.technology_catalogue import TEMPLATES
from app.services.technology_stack_service import assess_stack, template_choices


def test_framework_catalogue():
    assert set(FRAMEWORKS) == {role.id for role in list_active_roles()}
    unique_ids = set()
    for role_id, framework in FRAMEWORKS.items():
        assert len(framework.sprints) == 4
        assert sum(sprint.planned_days for sprint in framework.sprints) == 28
        assert all(len(sprint.slots) == 5 for sprint in framework.sprints)
        slots = framework.slots
        assert [slot.sequence for slot in slots] == list(range(1, 21))
        assert {competency for slot in slots for competency in slot.competencies} == set(COMMON_COMPETENCIES)
        assert {skill for slot in slots for skill in slot.role_skill_ids} == {
            skill.id for skill in list_skills_for_role(role_id)
        }
        previous = {}
        for slot in slots:
            assert slot.id not in unique_ids
            assert all(dep.artifact_category in previous[dep.slot_id].artifact_categories for dep in slot.dependencies)
            assert slot.technical_outcome and slot.deliverable_formats
            unique_ids.add(slot.id)
            previous[slot.id] = slot
    assert len(unique_ids) == 100


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda template: template.id)
def test_curated_stack_coverage(template):
    outcome = assess_stack(StackValidationRequest(role_id=template.role_id, technologies=template_choices(template)))
    links = {link.skill_id: link.technology_id for link in outcome.links}
    skills = [
        ApplicableSkillView(
            id=skill.id, role_id=skill.role_id, name=skill.name, description=skill.description, active=True,
            display_order=skill.display_order, assessment_weight=skill.assessment_weight,
            source=skill.source, importance=skill.importance, self_rating=None, missing_rating=True,
            technology_id=links.get(skill.id),
        ) for skill in outcome.skills
    ]
    choices = list(outcome.candidate.technologies)
    assert all(skill_opportunities(template.role_id, skills, choices).values())
    assert not any(skill_opportunities(template.role_id, skills, [])[skill_id] for skill_id in links)
