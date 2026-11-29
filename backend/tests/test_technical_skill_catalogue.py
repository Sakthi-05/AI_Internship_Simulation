"""Tests for the predefined skill catalogue and its read-only API."""

from collections import Counter
from dataclasses import FrozenInstanceError, replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.students import router
from app.core.database import get_db
from app.core.security import create_access_token
from app.services.ai import ai_service
from app.services.technical_domain_catalog import list_active_roles
from app.services.technical_skill_catalogue import (
    SELF_RATING_SCALE,
    SKILL_CATALOGUE_VERSION,
    SkillCatalogueValidationError,
    SkillDefinition,
    SkillImportance,
    SkillRatingNotice,
    SkillSource,
    filter_skills_by_importance,
    get_skill,
    get_skill_rating_notice,
    is_willing_to_use_technology,
    list_active_role_skills,
    list_skills_for_role,
    resolve_assessment_weight,
    validate_applicable_catalogue_capacity,
    validate_self_rating,
    validate_skill_ownership,
)


EXPECTED_SKILLS = {
    "frontend_developer": (
        4,
        (
            "frontend_component_architecture",
            "frontend_ui_implementation",
            "frontend_state_management",
            "frontend_api_integration",
            "frontend_responsive_design",
            "frontend_form_handling",
            "frontend_client_side_routing",
            "frontend_browser_storage",
            "frontend_web_accessibility",
        ),
    ),
    "backend_developer": (
        5,
        (
            "backend_api_development",
            "backend_database_design",
            "backend_business_logic",
            "backend_authentication",
            "backend_authorization",
            "backend_data_validation",
            "backend_database_transactions",
            "backend_data_access",
            "backend_api_documentation",
        ),
    ),
    "full_stack_developer": (
        8,
        (
            "full_stack_ui_implementation",
            "full_stack_component_architecture",
            "full_stack_state_management",
            "full_stack_api_development",
            "full_stack_database_design",
            "full_stack_client_server_integration",
            "full_stack_authentication_and_authorization",
            "full_stack_business_logic",
            "full_stack_responsive_design",
            "full_stack_form_handling",
            "full_stack_client_side_routing",
            "full_stack_data_validation",
            "full_stack_session_management",
        ),
    ),
    "data_analyst": (
        6,
        (
            "data_analyst_data_preparation",
            "data_analyst_data_cleaning",
            "data_analyst_data_querying",
            "data_analyst_exploratory_data_analysis",
            "data_analyst_statistical_analysis",
            "data_analyst_data_visualization",
            "data_analyst_data_transformation",
            "data_analyst_data_aggregation",
            "data_analyst_data_quality_validation",
            "data_analyst_analytical_interpretation",
            "data_analyst_analytical_reporting",
        ),
    ),
    "mobile_app_developer": (
        5,
        (
            "mobile_mobile_ui_implementation",
            "mobile_screen_navigation",
            "mobile_state_management",
            "mobile_api_integration",
            "mobile_local_data_persistence",
            "mobile_form_handling",
            "mobile_asynchronous_operations",
            "mobile_responsive_mobile_layouts",
            "mobile_application_lifecycle",
            "mobile_application_permissions",
        ),
    ),
}


@pytest.mark.parametrize("role_id", EXPECTED_SKILLS)
def test_role_catalogue_has_stable_ids_order_tiers_and_ownership(role_id):
    critical_count, ids = EXPECTED_SKILLS[role_id]
    skills = list_skills_for_role(role_id)
    assert tuple(skill.id for skill in skills) == ids
    assert [skill.display_order for skill in skills] == list(range(1, len(ids) + 1))
    assert filter_skills_by_importance(skills, SkillImportance.CRITICAL) == skills[:critical_count]
    assert filter_skills_by_importance(skills, SkillImportance.INTERMEDIATE) == skills[critical_count:]
    assert filter_skills_by_importance(skills, SkillImportance.OPTIONAL) == ()
    for skill in skills:
        assert skill.active and skill.name.strip() and skill.description.strip()
        assert skill.role_id == role_id and skill.source == SkillSource.ROLE_SPECIFIC
        assert get_skill(skill.id) is validate_skill_ownership(role_id, skill.id) is skill
        with pytest.raises(FrozenInstanceError):
            skill.importance = SkillImportance.OPTIONAL
    validate_applicable_catalogue_capacity(role_id, skills)


def test_master_totals_uniqueness_and_role_order():
    skills = list_active_role_skills()
    assert SKILL_CATALOGUE_VERSION == "1.0.0"
    assert list(EXPECTED_SKILLS) == [role.id for role in list_active_roles()]
    assert skills == tuple(skill for role in EXPECTED_SKILLS for skill in list_skills_for_role(role))
    assert len(skills) == len({skill.id for skill in skills}) == 52
    assert Counter(skill.importance for skill in skills) == {
        SkillImportance.CRITICAL: 28, SkillImportance.INTERMEDIATE: 24,
    }


@pytest.mark.parametrize("importance,weight", list(zip(SkillImportance, (3, 2, 1), strict=True)))
@pytest.mark.parametrize("source", list(SkillSource))
def test_weight_is_derived_from_importance_regardless_of_source(importance, weight, source):
    definition = replace(get_skill("backend_api_development"), importance=importance, source=source)
    assert definition.assessment_weight == resolve_assessment_weight(importance) == weight


@pytest.mark.parametrize("role_id", ["", "unknown", "Backend_Developer", "backend_developer "])
def test_invalid_role_id(role_id):
    with pytest.raises(SkillCatalogueValidationError, match="internship role ID"):
        list_skills_for_role(role_id)


@pytest.mark.parametrize("skill_id", ["", "unknown", "backend_API_development", "backend_api_development "])
def test_invalid_skill_id(skill_id):
    with pytest.raises(SkillCatalogueValidationError, match="predefined skill ID"):
        get_skill(skill_id)


def test_skill_ownership_rejects_cross_role_selection():
    with pytest.raises(SkillCatalogueValidationError, match="not active for role"):
        validate_skill_ownership("frontend_developer", "backend_api_development")


@pytest.mark.parametrize("value", range(6))
def test_valid_self_ratings_and_willingness(value):
    assert validate_self_rating(value) == value
    assert is_willing_to_use_technology(value) is (value > 0)


@pytest.mark.parametrize("value", [-1, 6, True, False, None, "1", 1.0, [], {}])
def test_invalid_self_ratings(value):
    with pytest.raises(SkillCatalogueValidationError, match="must be an integer"):
        validate_self_rating(value)


def test_preference_conflicts_and_informational_gap_preserve_skill():
    critical = get_skill("backend_api_development")
    intermediate = get_skill("backend_data_access")
    assert "does not want" in dict(SELF_RATING_SCALE)[0]
    assert "wants to work" in dict(SELF_RATING_SCALE)[1]
    for skill in (critical, intermediate):
        assert get_skill_rating_notice(skill, 0) == SkillRatingNotice.MANDATORY_PREFERENCE_CONFLICT
    assert get_skill_rating_notice(critical, 1) == SkillRatingNotice.CRITICAL_KNOWLEDGE_GAP
    assert get_skill_rating_notice(intermediate, 1) is None
    assert get_skill_rating_notice(critical, 2) is None
    optional = replace(critical, source=SkillSource.ADDITIONAL, importance=SkillImportance.OPTIONAL)
    assert get_skill_rating_notice(optional, 0) is None
    assert critical.assessment_weight == 3 and validate_skill_ownership(critical.role_id, critical.id) is critical


def applicable_skills(critical, intermediate, optional):
    return [
        SkillDefinition(
            id=f"backend_{category.value.lower()}_{i}", role_id="backend_developer",
            name="Fixture skill", description="Applicability test fixture.", source=SkillSource.STACK_SPECIFIC,
            importance=category, display_order=i + 1,
        )
        for category, count in zip(SkillImportance, (critical, intermediate, optional), strict=True)
        for i in range(count)
    ]


@pytest.mark.parametrize("counts", [(16, 6, 1), (16, 6, 2), (17, 7, 0)])
def test_applicable_capacity_boundaries(counts):
    validate_applicable_catalogue_capacity("backend_developer", applicable_skills(*counts))


@pytest.mark.parametrize("counts,issue", [
    ((17, 6, 1), "17 CRITICAL skills for 16"),
    ((16, 7, 1), "7 INTERMEDIATE skills for 6"),
    ((16, 6, 3), "3 OPTIONAL skills for 2"),
    ((18, 7, 0), "18 CRITICAL skills for 17"),
    ((17, 8, 0), "8 INTERMEDIATE skills for 7"),
])
def test_applicable_capacity_excess(counts, issue):
    with pytest.raises(SkillCatalogueValidationError, match=issue):
        validate_applicable_catalogue_capacity("backend_developer", applicable_skills(*counts))


def test_applicable_capacity_rejects_duplicate_inactive_and_cross_role_entries():
    skill = get_skill("backend_api_development")
    with pytest.raises(SkillCatalogueValidationError, match="Duplicate applicable skill ID"):
        validate_applicable_catalogue_capacity(skill.role_id, [skill, replace(skill, source=SkillSource.ADDITIONAL)])
    with pytest.raises(SkillCatalogueValidationError, match="not active for role"):
        validate_applicable_catalogue_capacity(skill.role_id, [replace(skill, active=False)])
    with pytest.raises(SkillCatalogueValidationError, match="not active for role"):
        validate_applicable_catalogue_capacity("frontend_developer", [skill])


def test_role_skill_api_enforces_auth_and_uses_no_database_or_ai(monkeypatch):
    def forbidden():
        pytest.fail("Catalogue must not use a database session or AI provider")

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = forbidden
    monkeypatch.setattr(ai_service, "get_ai_service", forbidden)
    token = create_access_token(student_id="skill-catalogue-student", role="student")
    headers = {"Authorization": f"Bearer {token}"}
    base = "/api/technical-catalogue/roles"
    with TestClient(app) as client:
        path = f"{base}/backend_developer/skills"
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
        assert client.get(f"{base}/unknown/skills", headers=headers).status_code == 404
        for role_id, (_, ids) in EXPECTED_SKILLS.items():
            response = client.get(f"{base}/{role_id}/skills", headers=headers)
            assert response.status_code == 200
            result = response.json()
            assert set(result) == {
                "skill_catalogue_version", "role_id", "skills", "importance_weights", "self_rating_scale",
            }
            assert result["skill_catalogue_version"] == SKILL_CATALOGUE_VERSION
            assert result["role_id"] == role_id
            assert result["importance_weights"] == {"CRITICAL": 3, "INTERMEDIATE": 2, "OPTIONAL": 1}
            assert result["self_rating_scale"] == [
                {"value": value, "description": text} for value, text in SELF_RATING_SCALE
            ]
            assert tuple(item["id"] for item in result["skills"]) == ids
            for order, item in enumerate(result["skills"], start=1):
                assert item["role_id"] == role_id and item["source"] == "ROLE_SPECIFIC"
                assert item["display_order"] == order and item["active"] is True
                assert item["name"] and item["description"]
                assert item["assessment_weight"] == result["importance_weights"][item["importance"]]
